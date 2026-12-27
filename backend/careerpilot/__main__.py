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
from sqlalchemy.exc import DatabaseError

from careerpilot.app import create_app
from careerpilot.backups import BackupError, list_backups, prepare_restore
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
    parser.add_argument(
        "--restore",
        metavar="NAME",
        help="replace the data with this backup, or with the newest one: --restore newest",
    )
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
        if build and args.restore:
            print("Close the CareerPilot window first, then restore again.", file=sys.stderr)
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
        if args.restore:
            _restore(config, args.restore)
        app = create_app(config)
    except (BackupError, DatabaseVersionError) as exc:
        print(exc, file=sys.stderr)
        return 1
    except DatabaseError as exc:
        logging.getLogger(__name__).error("The database cannot be used: %s", type(exc.orig))
        print(
            "The database cannot be read. It may be damaged, or another program is using it. "
            "Restart your PC and try again.\n"
            "To go back to your newest backup, run: start.cmd --restore newest\n"
            "The database as it is now is kept in the backups folder.",
            file=sys.stderr,
        )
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


def _restore(config: Config, name: str) -> None:
    if name == "newest":
        # A copy of a damaged database is not a backup to go back to.
        usable = [backup.name for backup in list_backups(config) if backup.reason != "damaged"]
        if not usable:
            raise BackupError(f"There are no backups in {config.backup_dir}")
        name = usable[0]
    prepare_restore(config, name)
    print(f"Restoring {name}", flush=True)


def _drop_tracebacks(record: logging.LogRecord) -> bool:
    if record.exc_info and record.exc_info[0]:
        record.msg = f"{record.getMessage().splitlines()[0]} ({record.exc_info[0].__name__})"
        record.args, record.exc_info = None, None
    return True


if __name__ == "__main__":
    sys.exit(main())
