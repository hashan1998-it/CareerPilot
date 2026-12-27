"""SQLite engine, sessions and migrations."""

import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config as AlembicConfig
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import URL, Engine, create_engine, event
from sqlalchemy.orm import Session

from careerpilot.config import Config

MIGRATIONS = Path(__file__).parent / "migrations"


class DatabaseVersionError(RuntimeError):
    """The database was created by a version of the app that this one does not know."""


def make_engine(db_path: Path) -> Engine:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(URL.create("sqlite", database=str(db_path)))

    @event.listens_for(engine, "connect")
    def _pragmas(connection: Any, _record: Any) -> None:
        cursor = connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.close()

    return engine


def begin_write(session: Session) -> None:
    """Take the write lock before reading, so that nothing changes between read and write."""
    session.connection().exec_driver_sql("BEGIN IMMEDIATE")


def alembic_config() -> AlembicConfig:
    cfg = AlembicConfig()
    cfg.set_main_option("script_location", str(MIGRATIONS).replace("%", "%%"))
    return cfg


def current_revision(engine: Engine) -> str | None:
    with engine.connect() as connection:
        return MigrationContext.configure(connection).get_current_revision()


def backup_database(db_path: Path, backup_dir: Path, label: str) -> Path:
    """Copy a live database safely, including pages still in the write-ahead log."""
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    target = backup_dir / f"careerpilot-{label}-{stamp}.db"
    unfinished = target.with_suffix(".part")  # So that half a copy never looks like a backup.
    try:
        with closing(sqlite3.connect(db_path)) as src, closing(sqlite3.connect(unfinished)) as dst:
            src.backup(dst)
            result = dst.execute("PRAGMA integrity_check").fetchone()[0]
        if result != "ok":
            raise RuntimeError("The backup failed its integrity check.")
        unfinished.replace(target)
    finally:
        unfinished.unlink(missing_ok=True)
    return target


def migrate(engine: Engine, config: Config) -> None:
    """Bring the database to the latest schema, backing it up first if it has data."""
    cfg = alembic_config()
    script = ScriptDirectory.from_config(cfg)
    current = current_revision(engine)
    if current == script.get_current_head():
        return
    if current is not None:
        if current not in {revision.revision for revision in script.walk_revisions()}:
            raise DatabaseVersionError(
                f"The database is at unknown schema version {current}. "
                "It was probably created by a newer version of CareerPilot."
            )
        backup_database(config.db_path, config.backup_dir, f"before-migration-{current}")
    with engine.connect() as connection:
        # Rebuilding a table drops the old one, which would cascade-delete its child rows if
        # foreign keys were on. They cannot be switched off inside a transaction.
        connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
        connection.commit()
        try:
            # Python's sqlite3 does not open a transaction for DDL by itself.
            connection.exec_driver_sql("BEGIN IMMEDIATE")
            cfg.attributes["connection"] = connection
            command.upgrade(cfg, "head")
            if connection.exec_driver_sql("PRAGMA foreign_key_check").first():
                raise RuntimeError("The migration would leave broken references; it was undone.")
            connection.commit()
        finally:
            connection.invalidate()  # Never reuse a connection with foreign keys off.
