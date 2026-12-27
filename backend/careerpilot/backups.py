"""Backups of the database, which holds everything the user has saved.

A restore is checked and prepared at once but takes place at the next start, before anything
uses the database. The data of that moment is backed up first.
"""

import logging
import os
import shutil
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from alembic.script import ScriptDirectory

from careerpilot.config import Config
from careerpilot.db import alembic_config, backup_database

log = logging.getLogger(__name__)
REASONS = {
    "manual": "manual",
    "before-migration": "update",
    "before-restore": "restore",
    "damaged": "damaged",
}


class BackupError(Exception):
    """The message is shown to the user."""


@dataclass(frozen=True)
class Backup:
    name: str
    reason: str  # A value of REASONS, or "other" for a file the user put there.
    created_at: datetime
    size: int


def _reason(name: str) -> str:
    return next(
        (reason for key, reason in REASONS.items() if name.startswith(f"careerpilot-{key}-")),
        "other",
    )


def list_backups(config: Config) -> list[Backup]:
    """Newest first."""
    found = []
    for path in config.backup_dir.glob("*.db"):
        try:
            facts = path.stat()
        except OSError:
            continue  # Deleted just now.
        if path.is_file():
            made = datetime.fromtimestamp(facts.st_mtime, UTC)
            found.append(Backup(path.name, _reason(path.name), made, facts.st_size))
    return sorted(found, key=lambda backup: backup.created_at, reverse=True)


def _path(config: Config, name: str) -> Path:
    """Only a name from the list is accepted, so it can never point to another folder."""
    if name not in {backup.name for backup in list_backups(config)}:
        raise BackupError("This backup does not exist.")
    return config.backup_dir / name


def create_backup(config: Config) -> None:
    try:
        backup_database(config.db_path, config.backup_dir, "manual")
    except (OSError, sqlite3.Error, RuntimeError) as exc:
        log.error("Backup failed: %s", type(exc).__name__)
        raise BackupError(
            "The backup was not made. Check that there is enough free disk space."
        ) from exc


def delete_backup(config: Config, name: str) -> None:
    try:
        path = _path(config, name)
        path.unlink(missing_ok=True)
        Path(f"{path}-wal").unlink(missing_ok=True)  # Kept with a damaged database.
    except OSError as exc:
        raise BackupError("The backup could not be deleted. Another program may use it.") from exc


# Restoring


def pending(config: Config) -> bool:
    return config.restore_path.exists()


def cancel_restore(config: Config) -> None:
    config.restore_path.unlink(missing_ok=True)


def _check(path: Path) -> None:
    script = ScriptDirectory.from_config(alembic_config())
    known = {revision.revision for revision in script.walk_revisions()}
    unusable = "This file is damaged or is not a CareerPilot backup."
    try:
        with closing(sqlite3.connect(path)) as database:
            if database.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise BackupError(unusable)
            found = database.execute("SELECT version_num FROM alembic_version").fetchone()
            if not found:
                raise BackupError(unusable)
            if found[0] not in known:
                raise BackupError("This backup was made by a newer version of CareerPilot.")
            # Requests to Codex that waited back then must not be sent now.
            database.execute("UPDATE ai_tasks SET status = 'cancelled' WHERE status = 'queued'")
            database.commit()
    except sqlite3.Error as exc:
        raise BackupError(unusable) from exc


def prepare_restore(config: Config, name: str) -> None:
    """The backup itself is not changed."""
    source = _path(config, name)
    copy = config.restore_path.with_suffix(".part")
    try:
        shutil.copyfile(source, copy)
        _check(copy)
        os.replace(copy, config.restore_path)
    except OSError as exc:
        raise BackupError(
            "The backup could not be read. Check that there is enough free disk space."
        ) from exc
    finally:
        copy.unlink(missing_ok=True)


def apply_restore(config: Config) -> None:
    """Call before the database is opened. If it is interrupted, the next start repeats it."""
    if not pending(config):
        return
    try:
        _check(config.restore_path)
    except BackupError as exc:
        log.error("The restore was skipped: %s", exc)
        cancel_restore(config)
        return
    if config.db_path.exists():
        try:
            backup_database(config.db_path, config.backup_dir, "before-restore")
        except (sqlite3.Error, RuntimeError):
            _keep_damaged(config)
    # Changes of the old database that are still in its log do not belong to the new one.
    for suffix in ("-wal", "-shm"):
        Path(f"{config.db_path}{suffix}").unlink(missing_ok=True)
    os.replace(config.restore_path, config.db_path)
    log.info("A backup was restored.")


def _keep_damaged(config: Config) -> None:
    """A database that cannot be read is kept as it is, because someone may still repair it."""
    config.backup_dir.mkdir(parents=True, exist_ok=True)
    name = f"careerpilot-damaged-{datetime.now(UTC):%Y%m%dT%H%M%S%fZ}.db"
    shutil.copyfile(config.db_path, config.backup_dir / name)
    log_file = Path(f"{config.db_path}-wal")
    if log_file.exists():
        shutil.copyfile(log_file, config.backup_dir / f"{name}-wal")
