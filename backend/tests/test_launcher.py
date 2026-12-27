"""Runs the real launcher as a separate process."""

import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from careerpilot.config import Config


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture
def launch(tmp_path):
    port = free_port()
    env = os.environ | {
        "CAREERPILOT_DATA_DIR": str(tmp_path / "data with space"),
        "CAREERPILOT_PORT": str(port),
        "CAREERPILOT_DISCOVERY": "off",  # Tests must never contact the real job sites.
    }
    started = []

    def start(command=("-m", "careerpilot"), **extra):
        process = subprocess.Popen(
            [sys.executable, *command, "--no-browser"],
            env=env | extra, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        )  # fmt: skip
        started.append(process)
        return process

    yield start, port
    for process in started:
        if process.poll() is None:
            process.kill()
        process.communicate()


def call(port, path, body=None, method=None):
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}/api/v1{path}", data=data,
        method=method or ("PUT" if data else "GET"), headers={"Content-Type": "application/json"},
    )  # fmt: skip
    with urllib.request.urlopen(request, timeout=5) as response:  # noqa: S310
        return json.load(response)


def delete_when_free(file):
    for _ in range(40):  # Windows closes the files of a killed program a moment later.
        try:
            return file.unlink()
        except PermissionError:
            time.sleep(0.25)
    raise AssertionError(f"{file.name} is still in use")


def wait_until_healthy(process, port):
    for _ in range(80):
        assert process.poll() is None, process.communicate()[0]
        try:
            return call(port, "/health")
        except OSError:
            time.sleep(0.25)
    raise AssertionError("The app did not start in time")


def test_data_survives_a_crash_and_only_one_copy_runs(launch):
    start, port = launch
    settings = {
        "theme": "dark",
        "discovery_interval_hours": 12,
        "ai_enabled": False,
        "ai_daily_limit": 5,
    }
    first = start()
    assert wait_until_healthy(first, port)["status"] == "ok"
    call(port, "/settings", settings)

    second = start()
    assert "already running" in second.communicate(timeout=20)[0]
    assert second.returncode == 0

    first.kill()  # No clean shutdown, as in a crash or power cut.
    first.wait(10)
    third = start()
    wait_until_healthy(third, port)
    assert call(port, "/settings") == settings


def test_an_older_copy_is_not_mistaken_for_this_one(launch):
    start, port = launch

    class OldCopy(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"app": "careerpilot", "version": "0.1.0", "status": "ok"}')

        def log_message(self, *_args):
            pass

    with HTTPServer(("127.0.0.1", port), OldCopy) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        process = start()
        output = process.communicate(timeout=20)[0]
        server.shutdown()
    assert process.returncode == 1
    assert "older copy of CareerPilot is still running" in output


def test_ctrl_c_stops_it_without_an_error(launch):
    start, _ = launch
    # Windows cannot send Ctrl+C to one background process, so it sends itself the same signal.
    code = (
        "import signal, sys, threading; from careerpilot.__main__ import main, running_build; "
        "from careerpilot.config import Config; "
        "stop = lambda: signal.raise_signal(signal.SIGINT) if running_build(Config.from_env()) "
        "else again(); "
        "again = lambda: threading.Timer(0.25, stop).start(); again(); sys.exit(main())"
    )
    process = start(command=["-c", code])
    output = process.communicate(timeout=30)[0]
    assert process.returncode == 0, output
    assert output.rstrip().endswith("CareerPilot has stopped.")
    assert "Traceback" not in output


def test_port_used_by_another_program_is_explained(launch):
    start, port = launch
    with socket.socket() as other:
        other.bind(("127.0.0.1", port))
        process = start()
        output = process.communicate(timeout=20)[0]
    assert process.returncode == 1
    assert "in use by another program" in output


def test_bad_configuration_is_explained(launch):
    start, _ = launch
    process = start(CAREERPILOT_PORT="abc")
    assert "CAREERPILOT_PORT" in process.communicate(timeout=20)[0]
    assert process.returncode == 2


def test_config_defaults(monkeypatch, tmp_path):
    for name in ("CAREERPILOT_DATA_DIR", "CAREERPILOT_PORT", "CAREERPILOT_DEV_ORIGINS"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    config = Config.from_env()
    assert config.data_dir == tmp_path / "CareerPilot"
    assert config.url == "http://127.0.0.1:8765"
    assert config.dev_origins == frozenset()


def test_a_damaged_database_is_explained_and_the_newest_backup_restored(launch, tmp_path):
    start, port = launch
    settings = {"theme": "dark", "discovery_interval_hours": 12}
    process = start()
    wait_until_healthy(process, port)
    call(port, "/settings", settings)
    call(port, "/backups", method="POST")
    refused = start(["-m", "careerpilot", "--restore", "newest"])
    assert "Close the CareerPilot window first" in refused.communicate(timeout=20)[0]
    process.kill()
    process.wait(10)

    data = tmp_path / "data with space"
    for file in data.glob("careerpilot.db*"):
        delete_when_free(file)
    (data / "careerpilot.db").write_bytes(b"damaged" * 1000)
    broken = start()
    output = broken.communicate(timeout=20)[0]
    assert broken.returncode == 1
    assert "start.cmd --restore newest" in output
    assert "Traceback" not in output

    wait_until_healthy(start(["-m", "careerpilot", "--restore", "newest"]), port)
    assert call(port, "/settings")["theme"] == "dark"
