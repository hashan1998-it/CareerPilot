"""Backups and restoring them, with invented data."""

import shutil
import sqlite3
from contextlib import closing

import pytest
from fake_ai import FakeAI
from fastapi.testclient import TestClient

from careerpilot import backups
from careerpilot.app import create_app
from careerpilot.config import Config

API = "/api/v1"


def theme(client, value=None):
    settings = client.get(f"{API}/settings").json()
    if value:
        assert client.put(f"{API}/settings", json=settings | {"theme": value}).status_code == 200
    return value or settings["theme"]


def make(client):
    response = client.post(f"{API}/backups")
    assert response.status_code == 201, response.text
    return response.json()["backups"][0]["name"]


def restart(config: Config):
    return TestClient(create_app(config, FakeAI()), base_url=config.url)


def test_a_restore_takes_place_at_the_next_start(client, config):
    theme(client, "dark")
    name = make(client)
    theme(client, "light")
    state = client.post(f"{API}/backups/{name}/restore").json()
    assert state["restore_pending"] is True
    assert theme(client) == "light"  # Not yet.
    client.app.state.engine.dispose()
    with restart(config) as again:
        assert theme(again) == "dark"
        state = again.get(f"{API}/backups").json()
        assert state["restore_pending"] is False
        assert {row["reason"] for row in state["backups"]} == {"manual", "restore"}
        # What was replaced can be brought back in the same way.
        kept = next(row["name"] for row in state["backups"] if row["reason"] == "restore")
        again.post(f"{API}/backups/{kept}/restore")
    with restart(config) as last:
        assert theme(last) == "light"


def test_a_restore_can_be_cancelled(client, config):
    name = make(client)
    client.post(f"{API}/backups/{name}/restore")
    assert client.delete(f"{API}/restore").json()["restore_pending"] is False
    assert not config.restore_path.exists()


def test_waiting_codex_requests_are_not_sent_after_a_restore(client, config):
    name = make(client)
    with closing(sqlite3.connect(config.backup_dir / name)) as database:
        database.execute(
            "INSERT INTO ai_tasks (kind, status, input_hash, created_at) "
            "VALUES ('connection_test', 'queued', 'x', '2026-01-01 00:00:00')"
        )
        database.commit()
    client.post(f"{API}/backups/{name}/restore")
    with closing(sqlite3.connect(config.restore_path)) as database:
        assert database.execute("SELECT status FROM ai_tasks").fetchall() == [("cancelled",)]


@pytest.mark.parametrize("kind", ["text", "empty", "other", "newer"])
def test_unusable_files_are_refused(client, config, kind):
    path = config.backup_dir / "mine.db"
    config.backup_dir.mkdir(exist_ok=True)
    if kind == "text":
        path.write_text("not a database" * 100)
    elif kind == "empty":
        path.touch()
    elif kind == "other":
        with closing(sqlite3.connect(path)) as database:
            database.execute("CREATE TABLE things (id)")
    else:
        shutil.copy(config.backup_dir / make(client), path)
        with closing(sqlite3.connect(path)) as database:
            database.execute("UPDATE alembic_version SET version_num = '9999'")
            database.commit()
    answer = client.post(f"{API}/backups/mine.db/restore")
    assert (answer.status_code, answer.json()["code"]) == (409, "backup_problem")
    assert ("newer" in answer.json()["message"]) is (kind == "newer")
    assert list(config.data_dir.glob("restore*")) == []


@pytest.mark.parametrize("name", ["..%5Ccareerpilot.db", "careerpilot.db", "..", "%2e%2e%2fx.db"])
def test_only_listed_backups_can_be_used(client, config, name):
    make(client)
    assert client.post(f"{API}/backups/{name}/restore").status_code in {404, 405, 409}
    assert client.delete(f"{API}/backups/{name}").status_code in {404, 405, 409}
    assert config.db_path.exists()
    assert not config.restore_path.exists()


def test_a_backup_can_be_deleted(client):
    name = make(client)
    assert client.delete(f"{API}/backups/{name}").json()["backups"] == []
    assert client.delete(f"{API}/backups/{name}").json()["message"] == "This backup does not exist."


def test_a_failed_backup_leaves_nothing_behind(client, config, monkeypatch):
    def full(*_args):
        raise OSError("No space left")

    monkeypatch.setattr("pathlib.Path.replace", full)
    assert client.post(f"{API}/backups").json()["code"] == "backup_problem"
    assert list(config.backup_dir.iterdir()) == []


def test_a_damaged_database_is_kept_and_replaced(client, config):
    theme(client, "dark")
    name = make(client)
    client.app.state.engine.dispose()
    config.db_path.write_bytes(b"damaged" * 1000)
    backups.prepare_restore(config, name)
    with restart(config) as again:
        assert theme(again) == "dark"
        rows = again.get(f"{API}/backups").json()["backups"]
        assert "damaged" in {row["reason"] for row in rows}
        kept = next(row["name"] for row in rows if row["reason"] == "damaged")
        assert (config.backup_dir / kept).read_bytes().startswith(b"damaged")


def test_a_prepared_file_that_got_damaged_is_skipped(client, config):
    theme(client, "dark")
    client.app.state.engine.dispose()
    config.restore_path.write_bytes(b"x" * 5000)
    with restart(config) as again:
        assert theme(again) == "dark"
    assert not config.restore_path.exists()
