"""Runs the real launcher as a separate process."""

import json
import os
import socket
import subprocess
import sys
import time
import urllib.request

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

    def start(**extra):
        process = subprocess.Popen(
            [sys.executable, "-m", "careerpilot", "--no-browser"],
            env=env | extra, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        )  # fmt: skip
        started.append(process)
        return process

    yield start, port
    for process in started:
        if process.poll() is None:
            process.kill()
        process.communicate()


def call(port, path, body=None):
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}/api/v1{path}", data=data,
        method="PUT" if data else "GET", headers={"Content-Type": "application/json"},
    )  # fmt: skip
    with urllib.request.urlopen(request, timeout=5) as response:  # noqa: S310
        return json.load(response)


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
