"""Runs the official Codex CLI, locked down, with the user's own ChatGPT sign-in.

Codex is an agent that normally has tools. Here it may only read a prompt and answer with JSON:
its tools are switched off, and a run is stopped if its event stream shows one being used
(docs/PHASE_00_FEASIBILITY.md, section 3).
"""

import json
import logging
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Sequence
from pathlib import Path
from typing import IO, Any

from careerpilot.ai.provider import AIError, Answer, Cancelled, Health, ProblemCode

log = logging.getLogger(__name__)
# Feature names and defaults change between versions. Add a version here only after
# `python codex_live_check.py` has passed with it.
TESTED_VERSIONS = frozenset({"0.180.0"})
TIMEOUT_SECONDS = 180.0
MAX_PROMPT_CHARACTERS = 60_000
MAX_OUTPUT_BYTES = 2_000_000
DISABLED = (
    "shell_tool", "unified_exec", "view_image", "apps", "plugins", "browser_use",
    "browser_use_external", "computer_use", "image_generation", "goals", "hooks",
    "tool_suggest", "skill_mcp_dependency_install", "multi_agent",
)  # fmt: skip
# Everything else in our environment stays here, above all API keys and other credentials.
PASSED_ON = (
    "SYSTEMROOT", "SYSTEMDRIVE", "USERPROFILE", "HOMEDRIVE", "HOMEPATH", "HOME", "LOCALAPPDATA",
    "APPDATA", "PROGRAMDATA", "COMSPEC", "TEMP", "TMP", "CODEX_HOME",
)  # fmt: skip
HARMLESS_EVENTS = frozenset({"thread.started", "turn.started", "error"})
HARMLESS_ITEMS = frozenset({"agent_message", "reasoning", "error"})
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def find_codex() -> list[str] | None:
    """The program itself, not npm's wrapper script, so that no command shell is involved."""
    found = shutil.which("codex")
    if found is None:
        return None
    path = Path(found)
    if path.suffix.lower() == ".exe":
        return [str(path)]
    package = "@openai/codex-*/vendor/*/bin/codex.exe"
    modules = path.parent / "node_modules"
    for base in (modules / "@openai" / "codex" / "node_modules", modules):
        for program in sorted(base.glob(package)):
            return [str(program)]
    return None


def environment() -> dict[str, str]:
    env = {name: os.environ[name] for name in PASSED_ON if name in os.environ}
    root = os.environ.get("SYSTEMROOT")
    env["PATH"] = str(Path(root) / "System32") if root else os.defpath
    return env


def problem_in(message: str) -> ProblemCode:
    """Codex has no stable error codes in this output, so go by the words."""
    if re.search(r"usage limit|rate limit|quota|too many requests|\b429\b|credits", message, re.I):
        return "quota"
    login = r"not logged in|log ?in again|sign in|unauthori[sz]ed|\b401\b|(?:access|refresh) token"
    return "not_logged_in" if re.search(login, message, re.I) else "unavailable"


class CodexProvider:
    model = "codex-default"

    def __init__(
        self, folder: Path, command: Sequence[str] | None = None, timeout: float = TIMEOUT_SECONDS
    ) -> None:
        self._folder = folder  # Outside the source code and the user's documents.
        self._command = command
        self._timeout = timeout

    def health(self) -> Health:
        """Uses only local commands. It sends nothing and costs nothing."""
        command = self._command or find_codex()
        if not command:
            return Health(problem="not_installed")
        try:
            found = re.search(r"\d+\.\d+\.\d+\S*", self._local(command, "--version"))
            version = found[0] if found else None
            if version not in TESTED_VERSIONS:
                return Health(version, "untested_version")
            login = self._local(command, "login", "status")
        except (OSError, subprocess.TimeoutExpired):
            return Health(problem="unavailable")
        if "Logged in using ChatGPT" in login:
            return Health(version)
        return Health(version, "wrong_login" if "Logged in" in login else "not_logged_in")

    @staticmethod
    def _local(command: Sequence[str], *arguments: str) -> str:
        done = subprocess.run(  # noqa: S603
            [*command, *arguments], env=environment(), stdin=subprocess.DEVNULL,
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20,
            creationflags=NO_WINDOW,
        )  # fmt: skip
        return done.stdout + done.stderr

    def ask(
        self,
        prompt: str,
        schema: dict[str, Any],
        cancel: threading.Event,
        model: str | None = None,
        effort: str = "low",
    ) -> Answer:
        if len(prompt) > MAX_PROMPT_CHARACTERS:
            raise AIError("too_large")
        # Checked every time: the user may have updated Codex or signed in differently.
        health = self.health()
        if health.problem:
            raise AIError(health.problem)
        command = self._command or find_codex()
        if not command:
            raise AIError("not_installed")
        self._folder.mkdir(parents=True, exist_ok=True)
        folder = Path(tempfile.mkdtemp(prefix="task-", dir=self._folder))
        try:
            schema_file = folder / "schema.json"
            schema_file.write_text(json.dumps(schema), encoding="utf-8")
            work = folder / "work"
            work.mkdir()
            options = arguments(work, schema_file, model, effort)
            return self._run([*command, *options], work, prompt, cancel)
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def _run(
        self, command: list[str], folder: Path, prompt: str, cancel: threading.Event
    ) -> Answer:
        deadline = time.monotonic() + self._timeout
        try:
            process = subprocess.Popen(  # noqa: S603
                command, cwd=folder, env=environment(), stdin=subprocess.PIPE,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=NO_WINDOW,
                start_new_session=sys.platform != "win32",
            )  # fmt: skip
        except OSError as exc:
            raise AIError("unavailable") from exc
        if not (process.stdin and process.stdout and process.stderr):  # Never, with pipes.
            raise AIError("internal")
        lines: queue.Queue[bytes | None] = queue.Queue()
        notes: list[bytes] = []
        threads = [
            threading.Thread(target=_write, args=(process.stdin, prompt), daemon=True),
            threading.Thread(target=_read, args=(process.stdout, lines), daemon=True),
            threading.Thread(target=_keep_end, args=(process.stderr, notes), daemon=True),
        ]
        for thread in threads:
            thread.start()
        try:
            events = Events()
            size = 0
            while True:
                if cancel.is_set():
                    raise Cancelled
                if time.monotonic() > deadline:
                    raise AIError("timeout")
                try:
                    line = lines.get(timeout=0.1)
                except queue.Empty:
                    continue
                if line is None:
                    break
                size += len(line)
                if size > MAX_OUTPUT_BYTES:
                    raise AIError("malformed")
                events.add(line)
            try:
                code = process.wait(timeout=5)
            except subprocess.TimeoutExpired as exc:
                raise AIError("timeout") from exc
            threads[2].join(timeout=2)
            return events.answer(code, b"".join(notes).decode("utf-8", "replace"))
        finally:
            _kill(process)
            for stream in (process.stdout, process.stderr):
                stream.close()


def arguments(
    folder: Path, schema: Path, model: str | None = None, effort: str = "low"
) -> list[str]:
    options = [
        "exec", "--ignore-user-config", "--ignore-rules", "--ephemeral", "--skip-git-repo-check",
        "--sandbox", "read-only", "--web-search", "disabled", "--no-subagents",
        "--no-read-memories", "--effort", effort, "-c", 'approval_policy="never"',
    ]  # fmt: skip
    if model:
        options += ["--model", model]
    for feature in DISABLED:
        options += ["--disable", feature]
    return [*options, "-C", str(folder), "--output-schema", str(schema), "--json", "-"]


class Events:
    """Follows one run. Anything that is not known to be harmless ends it."""

    def __init__(self) -> None:
        self._text: str | None = None
        self._usage: dict[str, Any] | None = None
        self._problem: str | None = None

    def add(self, line: bytes) -> None:
        if not line.strip():
            return
        try:
            event = json.loads(line)
            kind = event["type"]
            if kind in ("item.started", "item.updated", "item.completed"):
                item = event["item"]
                if item["type"] not in HARMLESS_ITEMS:
                    log.warning("Codex tried to use a tool: %r", str(item["type"])[:40])
                    raise AIError("unsafe")
                if kind == "item.completed" and item["type"] == "agent_message":
                    self._text = str(item["text"])
            elif kind == "turn.completed":
                self._usage = dict(event.get("usage") or {})
            elif kind == "turn.failed":
                self._problem = str((event.get("error") or {}).get("message", ""))
            elif kind not in HARMLESS_EVENTS:
                log.warning("Unknown Codex event: %r", str(kind)[:40])
                raise AIError("unsafe")
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise AIError("malformed") from exc

    def answer(self, exit_code: int, notes: str) -> Answer:
        if self._problem is not None:
            raise AIError(problem_in(self._problem))
        if exit_code != 0 or self._usage is None:
            raise AIError(problem_in(notes) if exit_code else "malformed")
        if self._text is None:
            raise AIError("malformed")
        return Answer(
            self._text, _number(self._usage, "input_tokens"), _number(self._usage, "output_tokens")
        )


def _number(usage: dict[str, Any], name: str) -> int | None:
    value = usage.get(name)
    return value if isinstance(value, int) else None


def _write(stream: IO[bytes], prompt: str) -> None:
    try:
        with stream:
            stream.write(prompt.encode("utf-8"))
    except OSError:
        pass  # It ended early; its exit code tells why.


def _read(stream: IO[bytes], lines: "queue.Queue[bytes | None]") -> None:
    try:
        while line := stream.readline(MAX_OUTPUT_BYTES + 1):
            lines.put(line)
    except (OSError, ValueError):
        pass  # The run was stopped.
    lines.put(None)


def _keep_end(stream: IO[bytes], notes: list[bytes]) -> None:
    try:
        while part := stream.readline(4096):
            notes.append(part)
            del notes[:-20]
    except (OSError, ValueError):
        pass


def _kill(process: subprocess.Popen[bytes]) -> None:
    """Also ends anything the program started itself."""
    if process.poll() is not None:
        return
    if sys.platform == "win32":
        taskkill = Path(os.environ["SYSTEMROOT"]) / "System32" / "taskkill.exe"
        subprocess.run(  # noqa: S603
            [str(taskkill), "/PID", str(process.pid), "/T", "/F"],
            capture_output=True, check=False, creationflags=NO_WINDOW,
        )  # fmt: skip
    else:
        os.killpg(process.pid, 9)
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        log.error("A stopped Codex run did not end")
