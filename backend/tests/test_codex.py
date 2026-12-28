"""The Codex adapter, with a fake program in place of Codex. Nothing here contacts OpenAI."""

import json
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
from pydantic import Field

from careerpilot.ai import codex
from careerpilot.ai.codex import CodexProvider, find_codex, problem_in
from careerpilot.ai.kinds import ConnectionTest
from careerpilot.ai.output import Output
from careerpilot.ai.provider import AIError, Cancelled, Health, strict_schema

FAKE = str(Path(__file__).parent / "fake_codex.py")
SCHEMA = strict_schema(ConnectionTest)


@pytest.fixture
def provider(tmp_path):
    def make(mode="fine", timeout=20.0):
        command = [sys.executable, FAKE, mode, str(tmp_path / "record.json")]
        return CodexProvider(tmp_path / "ai", command, timeout)

    return make


def ask(provider, prompt="Synthetic", cancel=None):
    return provider.ask(prompt, SCHEMA, cancel or threading.Event())


def alive(pid):
    listing = subprocess.run(
        ["tasklist", "/FI", f"PID eq {pid}", "/NH"],  # noqa: S607
        capture_output=True,
        text=True,
        check=True,
    )
    return str(pid) in listing.stdout


def test_a_run_is_locked_down_and_leaves_nothing_behind(provider, tmp_path, monkeypatch):
    for name in ("OPENAI_API_KEY", "CODEX_API_KEY", "ANTHROPIC_API_KEY", "MY_PRIVATE_VALUE"):
        monkeypatch.setenv(name, "synthetic-secret")
    prompt = 'Ünïcode "quotes" & | > %PATH% $(x)\nsecond line'
    answer = ask(provider(), prompt)
    assert json.loads(answer.text) == {"skills": ["Python", "é"]}
    assert (answer.input_tokens, answer.output_tokens) == (50, 5)

    call = json.loads((tmp_path / "record.json").read_text("utf-8"))
    assert call["prompt"] == prompt
    assert call["schema"] == SCHEMA
    assert "synthetic-secret" not in json.dumps(call["env"])
    assert not any("KEY" in name for name in call["env"])
    args = call["args"]
    assert not any("quotes" in arg for arg in args)  # Not visible in the list of processes.
    assert args[args.index("--sandbox") + 1] == "read-only"
    assert args[args.index("--web-search") + 1] == "disabled"
    disabled = {args[n + 1] for n, arg in enumerate(args) if arg == "--disable"}
    assert disabled >= {"shell_tool", "unified_exec", "view_image", "apps", "plugins"}
    assert "--model" not in args
    assert args[args.index("--effort") + 1] == "low"
    assert {"--ephemeral", "--ignore-user-config", "--ignore-rules"} <= set(args)
    assert call["files"] == []  # An empty working folder...
    assert Path(call["cwd"]).is_relative_to(tmp_path / "ai")
    assert list((tmp_path / "ai").iterdir()) == []  # ...that is removed afterwards.


def test_a_task_can_name_its_model_and_effort(provider, tmp_path):
    provider().ask("Synthetic", SCHEMA, threading.Event(), "some-model", "medium")
    args = json.loads((tmp_path / "record.json").read_text("utf-8"))["args"]
    assert args[args.index("--model") + 1] == "some-model"
    assert args[args.index("--effort") + 1] == "medium"


@pytest.mark.parametrize(
    ("mode", "code"),
    [
        ("quota", "quota"),
        ("expired", "not_logged_in"),
        ("offline", "unavailable"),
        ("crash", "unavailable"),
        ("tool", "unsafe"),
        ("patch", "unsafe"),
        ("new-event", "unsafe"),
        ("not-json", "malformed"),
        ("flood", "malformed"),
        ("silent", None),
        ("unfinished", "malformed"),
        ("new-version", "untested_version"),
        ("signed-out", "not_logged_in"),
        ("api-key", "wrong_login"),
    ],
)
def test_failures(provider, tmp_path, mode, code):
    if code is None:  # The text of a remark is returned; the task then refuses it as an answer.
        assert ask(provider(mode)).text == "Let me see."
        return
    before = time.monotonic()
    with pytest.raises(AIError) as caught:
        ask(provider(mode))
    assert caught.value.code == code
    assert "synthetic secret detail" not in str(caught.value)
    assert time.monotonic() - before < 15  # A run that uses a tool is stopped, not awaited.
    assert not list((tmp_path / "ai").glob("*"))
    if mode in ("new-version", "signed-out", "api-key"):
        assert not (tmp_path / "record.json").exists()  # Nothing was sent.


def test_cancelling_and_timeouts_end_the_whole_process_tree(provider, tmp_path):
    pids = tmp_path / "record.json.pids"
    cancel = threading.Event()

    def cancel_when_running():
        while not pids.exists():
            time.sleep(0.02)
        time.sleep(0.2)
        cancel.set()

    threading.Thread(target=cancel_when_running).start()
    with pytest.raises(Cancelled):
        ask(provider("slow"), cancel=cancel)
    first = pids.read_text().split()
    pids.unlink()
    with pytest.raises(AIError) as caught:
        ask(provider("slow", timeout=2.5))
    assert caught.value.code == "timeout"
    assert len(first) == 2
    assert not any(alive(pid) for pid in [*first, *pids.read_text().split()])


def test_health(provider, tmp_path, monkeypatch):
    assert provider().health() == Health("0.180.0")
    assert provider("new-version").health() == Health("9.9.9", "untested_version")
    missing = CodexProvider(tmp_path, [str(tmp_path / "missing.exe")])
    assert missing.health().problem == "unavailable"
    monkeypatch.setenv("PATH", str(tmp_path))
    assert CodexProvider(tmp_path).health() == Health(problem="not_installed")


def test_the_real_program_is_found_behind_the_npm_script(tmp_path, monkeypatch):
    (tmp_path / "codex.cmd").write_text("@exit 1")
    monkeypatch.setenv("PATH", str(tmp_path))
    assert find_codex() is None  # The script itself is never run.
    folder = tmp_path / "node_modules/@openai/codex/node_modules/@openai/codex-win32-x64"
    program = folder / "vendor/x86_64-pc-windows-msvc/bin/codex.exe"
    program.parent.mkdir(parents=True)
    program.write_bytes(b"")
    assert find_codex() == [str(program)]


def test_too_much_text_is_not_sent(provider, tmp_path):
    with pytest.raises(AIError) as caught:
        ask(provider(), "x" * (codex.MAX_PROMPT_CHARACTERS + 1))
    assert caught.value.code == "too_large"
    assert not (tmp_path / "record.json").exists()


def test_wording_of_problems():
    assert problem_in("You've hit your usage limit.") == "quota"
    assert problem_in("exceeded retry limit, last status: 429 Too Many Requests") == "quota"
    assert problem_in("unexpected status 401 Unauthorized") == "not_logged_in"
    assert problem_in("The model is not supported") == "unavailable"


def test_strict_schema():
    class Inner(Output):
        title: str = Field(max_length=5)

    class Outer(Output):
        items: list[Inner] = Field(min_length=1)
        default: str | None

    schema = strict_schema(Outer)
    assert schema["required"] == ["items", "default"]  # Field names are kept...
    inner = schema["$defs"]["Inner"]
    assert inner["properties"] == {"title": {"type": "string"}}  # ...and keywords removed.
    assert inner["additionalProperties"] is schema["additionalProperties"] is False
    assert "minItems" not in json.dumps(schema)
