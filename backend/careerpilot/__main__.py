"""Launcher: python -m careerpilot"""

import argparse
import json
import logging
import socket
import sys
import threading
import time
import urllib.request
import webbrowser
from logging.handlers import RotatingFileHandler

import uvicorn

from careerpilot.app import create_app
from careerpilot.config import BUILD, HOST, Config
from careerpilot.db import DatabaseVersionError


def running_build(config: Config) -> str | None:
    """None when CareerPilot is not running. Older copies do not state their build."""
    try:
        with urllib.request.urlopen(f"{config.url}/api/v1/health", timeout=2) as response:  # noqa: S310
            body = json.load(response)
    except (OSError, ValueError):
        return None
    if not isinstance(body, dict) or body.get("app") != "careerpilot":
        return None
    return str(body.get("build", "older"))


def reserve_port(config: Config) -> socket.socket | None:
    """Bind before touching the database, so two copies can never run migrations at once."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if sys.platform == "win32":
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    try:
        sock.bind((HOST, config.port))
    except OSError:
        sock.close()
        return None
    return sock


def configure_logging(config: Config) -> None:
    config.log_dir.mkdir(parents=True, exist_ok=True)
    file = RotatingFileHandler(
        config.log_dir / "careerpilot.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8"
    )
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        handlers=[file, logging.StreamHandler()],
    )
    logging.getLogger("alembic").setLevel(logging.WARNING)  # It logs on every health check.


def open_when_ready(config: Config) -> None:
    for _ in range(60):
        if running_build(config):
            webbrowser.open(config.url)
            return
        time.sleep(0.25)


def main() -> int:
    parser = argparse.ArgumentParser(prog="careerpilot", description="Start CareerPilot.")
    parser.add_argument("--no-browser", action="store_true", help="do not open a browser window")
    args = parser.parse_args()
    try:
        config = Config.from_env()
    except ValueError as exc:
        print(f"Configuration problem: {exc}", file=sys.stderr)
        return 2

    sock = reserve_port(config)
    if sock is None:
        build = running_build(config)
        if build and build != BUILD:
            print(
                "An older copy of CareerPilot is still running. Close its window, "
                "then start CareerPilot again.",
                file=sys.stderr,
            )
            return 1
        if build:
            print(f"CareerPilot is already running at {config.url}")
            if not args.no_browser:
                webbrowser.open(config.url)
            return 0
        print(
            f"Port {config.port} is in use by another program. "
            "Close it, or set CAREERPILOT_PORT to a different number.",
            file=sys.stderr,
        )
        return 1

    configure_logging(config)
    print(f"CareerPilot is starting at {config.url} (press Ctrl+C to stop)", flush=True)
    try:
        app = create_app(config)
    except DatabaseVersionError as exc:
        print(exc, file=sys.stderr)
        return 1
    if not args.no_browser:
        threading.Thread(target=open_when_ready, args=(config,), daemon=True).start()
    # Uvicorn's own error log would print full tracebacks, which can contain personal data.
    logging.getLogger("uvicorn.error").addFilter(_drop_tracebacks)
    server = uvicorn.Server(uvicorn.Config(app, access_log=False, log_config=None))
    try:
        server.run(sockets=[sock])
    except KeyboardInterrupt:  # Raised again by Uvicorn after it has shut down properly.
        print("CareerPilot has stopped.", flush=True)
    return 0 if server.started else 1


def _drop_tracebacks(record: logging.LogRecord) -> bool:
    if record.exc_info and record.exc_info[0]:
        record.msg = f"{record.getMessage().splitlines()[0]} ({record.exc_info[0].__name__})"
        record.args, record.exc_info = None, None
    return True


if __name__ == "__main__":
    sys.exit(main())
