import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta, timezone

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, select
from sqlalchemy.exc import IntegrityError, StatementError
from sqlalchemy.orm import Session

from careerpilot import db
from careerpilot.models import Application, Base, Job, JobSource, Source, StatusHistory

HEAD = ScriptDirectory.from_config(db.alembic_config()).get_current_head()


@pytest.fixture
def engine(config):
    engine = db.make_engine(config.db_path)
    db.migrate(engine, config)
    yield engine
    engine.dispose()


def add_job(session, **values):
    job = Job(title="Synthetic Engineer", **values)
    session.add(job)
    session.flush()
    return job


def test_migrations_match_the_models(engine):
    with engine.connect() as connection:
        context = MigrationContext.configure(connection)
        assert compare_metadata(context, Base.metadata) == []
    assert set(inspect(engine).get_table_names()) - {"alembic_version"} == {
        "ai_tasks", "analyses", "applications", "companies", "discovery_runs", "documents",
        "interviews", "job_sources", "jobs", "matches", "mock_interviews", "preferences", "profile",
        "reminders", "settings", "sources", "status_history",
    }  # fmt: skip


def test_connections_use_wal_and_foreign_keys(engine):
    with engine.connect() as connection:
        assert connection.exec_driver_sql("PRAGMA journal_mode").scalar() == "wal"
        assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1


def test_migrating_twice_makes_no_changes_or_backups(engine, config):
    db.migrate(engine, config)
    assert not config.backup_dir.exists()


def test_downgrade_and_upgrade_again(engine, config):
    cfg = db.alembic_config()
    with engine.begin() as connection:
        cfg.attributes["connection"] = connection
        command.downgrade(cfg, "base")
    assert set(inspect(engine).get_table_names()) == {"alembic_version"}
    db.migrate(engine, config)
    assert db.current_revision(engine) == HEAD


def test_newer_database_is_refused_and_left_alone(engine, config):
    with engine.begin() as connection:
        connection.exec_driver_sql("UPDATE alembic_version SET version_num = '9999'")
    with pytest.raises(db.DatabaseVersionError):
        db.migrate(engine, config)
    assert db.current_revision(engine) == "9999"


@pytest.fixture
def next_migration(monkeypatch, tmp_path):
    """Use a copy of the migrations with one synthetic follow-up that rebuilds a parent table."""

    def install(extra: str = ""):
        import shutil

        folder = tmp_path / "migrations"
        shutil.copytree(db.MIGRATIONS, folder, ignore=shutil.ignore_patterns("__pycache__"))
        (folder / "versions" / "9000_synthetic.py").write_text(
            "import sqlalchemy as sa\nfrom alembic import op\n"
            f"revision = '9000'\ndown_revision = '{HEAD}'\n"
            "def upgrade():\n"
            "    with op.batch_alter_table('jobs', recreate='always') as batch:\n"
            "        batch.add_column(sa.Column('synthetic', sa.String()))\n"
            f"    {extra or 'pass'}\n",
            encoding="utf-8",
        )
        monkeypatch.setattr(db, "MIGRATIONS", folder)

    return install


def seed_job_with_source(engine):
    with Session(engine) as session:
        source = Source(key="synthetic")
        session.add(source)
        job = add_job(session)
        session.add(JobSource(job_id=job.id, source_id=source.id or 1, content_hash="x"))
        session.commit()


def test_upgrade_backs_up_first_and_keeps_child_rows(engine, config, next_migration):
    seed_job_with_source(engine)
    next_migration()
    db.migrate(engine, config)
    assert db.current_revision(engine) == "9000"
    with Session(engine) as session:
        assert len(session.scalars(select(JobSource)).all()) == 1
    with engine.connect() as connection:
        assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
    (backup,) = config.backup_dir.iterdir()
    with closing(sqlite3.connect(backup)) as copy:
        assert copy.execute("SELECT version_num FROM alembic_version").fetchone() == (HEAD,)
        assert copy.execute("SELECT title FROM jobs").fetchall() == [("Synthetic Engineer",)]


@pytest.mark.parametrize(
    "extra", ["raise RuntimeError('synthetic')", "op.execute('DELETE FROM jobs')"]
)
def test_failed_or_damaging_upgrade_is_undone(engine, config, next_migration, extra):
    seed_job_with_source(engine)
    next_migration(extra)
    with pytest.raises(RuntimeError):
        db.migrate(engine, config)
    assert db.current_revision(engine) == HEAD
    assert "synthetic" not in {c["name"] for c in inspect(engine).get_columns("jobs")}
    with Session(engine) as session:
        assert len(session.scalars(select(Job)).all()) == 1


def test_times_round_trip_as_utc_and_naive_times_are_rejected(engine):
    colombo = timezone(timedelta(hours=5, minutes=30))
    with Session(engine) as session:
        job = add_job(session, published_at=datetime(2026, 12, 27, 5, 0, tzinfo=colombo))
        session.commit()
        session.refresh(job)
        assert job.published_at == datetime(2026, 12, 26, 23, 30, tzinfo=UTC)
        assert job.published_at.tzinfo is UTC
        with pytest.raises(StatementError):
            add_job(session, published_at=datetime(2026, 1, 1))


def test_unknown_job_facts_stay_unknown(engine):
    with Session(engine) as session:
        job = add_job(session)
        assert (job.country, job.expires_at, job.salary_json) == (None, None, None)
        assert job.work_mode == "unknown"


def test_constraints_prevent_bad_or_duplicate_data(engine):
    with Session(engine) as session:
        source = Source(key="synthetic")
        session.add(source)
        job = add_job(session)
        session.add(Application(job_id=job.id))
        session.add(
            JobSource(
                job_id=job.id, source_id=source.id, external_id="1",
                normalized_url="https://example.com/1", content_hash="x",
            )
        )  # fmt: skip
        session.commit()
        job_id, source_id = job.id, source.id
        bad_rows = [
            Application(job_id=job_id),
            Application(job_id=9999),
            Job(title="x", work_mode="somewhere"),
            StatusHistory(application_id=1, new_status="hired"),
            JobSource(job_id=job_id, source_id=source_id, external_id="1", content_hash="y"),
            JobSource(
                job_id=job_id, source_id=source_id, external_id="2",
                normalized_url="https://example.com/1", content_hash="y",
            ),
        ]  # fmt: skip
        for row in bad_rows:
            session.add(row)
            with pytest.raises(IntegrityError):
                session.commit()
            session.rollback()
