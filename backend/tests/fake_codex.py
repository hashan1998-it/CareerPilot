"""Pretends to be the Codex program: python fake_codex.py MODE RECORD-FILE [codex arguments]"""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

mode, record, *args = sys.argv[1:]
if args == ["--version"]:
    print("codex-cli 9.9.9" if mode == "new-version" else "codex-cli 0.180.0")
    sys.exit()
if args == ["login", "status"]:
    states = {"signed-out": "Not logged in", "api-key": "Logged in using an API key - sk-***"}
    print(states.get(mode, "Logged in using ChatGPT"), file=sys.stderr)
    sys.exit(1 if mode == "signed-out" else 0)

prompt = sys.stdin.buffer.read().decode()
schema = json.loads(Path(args[args.index("--output-schema") + 1]).read_text())
call = {"args": args, "env": dict(os.environ), "cwd": os.getcwd(), "files": os.listdir()}
Path(record).write_text(json.dumps(call | {"prompt": prompt, "schema": schema}), "utf-8")


def say(**event):
    print(json.dumps(event), flush=True)


def item(kind, state="completed", **extra):
    say(type=f"item.{state}", item={"id": "item_0", "type": kind, **extra})


def fail(message):
    say(type="error", message=message)
    say(type="turn.failed", error={"message": message})
    sys.exit(1)


say(type="thread.started", thread_id="synthetic")
say(type="turn.started")
item("reasoning", text="…")
if mode == "quota":
    fail("You've hit your usage limit. Try again later.")
if mode == "expired":
    fail("Your access token could not be refreshed. Please log in again.")
if mode == "offline":
    fail("stream disconnected before completion")
if mode == "crash":
    print("Error: synthetic secret detail", file=sys.stderr)
    sys.exit(3)
if mode == "slow":
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    Path(record + ".pids").write_text(f"{os.getpid()} {child.pid}")
    time.sleep(60)
if mode == "tool":
    item("tool_call", state="started", tool="exec")
    time.sleep(60)
if mode == "patch":
    item("file_change", changes=[])
if mode == "new-event":
    say(type="approval.requested")
if mode == "not-json":
    print("surprise", flush=True)
if mode == "flood":
    for _ in range(300):
        item("reasoning", text="x" * 10_000)
item("agent_message", text="Let me see.", phase="commentary")
if mode != "silent":
    item("agent_message", text='{"skills": ["Python", "é"]}', phase="final_answer")
if mode != "unfinished":
    say(type="turn.completed", usage={"input_tokens": 50, "output_tokens": 5})
