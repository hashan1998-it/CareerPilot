import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest
from fake_ai import FakeAI
from fastapi.testclient import TestClient

from careerpilot.app import create_app
from careerpilot.config import Config
from careerpilot.db import make_engine, migrate


@pytest.fixture(scope="session")
def empty_database(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Built once with the real migrations, which have their own tests, and then copied."""
    config = Config(data_dir=tmp_path_factory.mktemp("template"))
    engine = make_engine(config.db_path)
    migrate(engine, config)
    with engine.connect() as connection:
        connection.exec_driver_sql("PRAGMA wal_checkpoint(TRUNCATE)")
    engine.dispose()
    return config.db_path


@pytest.fixture
def config(tmp_path: Path) -> Config:
    static = tmp_path / "dist"
    (static / "assets").mkdir(parents=True)
    (static / "index.html").write_text(
        '<meta name="csp-nonce" content="" /><title>synthetic interface</title>', encoding="utf-8"
    )
    (static / "assets" / "app.js").write_text("1", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("private", encoding="utf-8")
    return Config(data_dir=tmp_path / "data", static_dir=static)


@pytest.fixture
def ai() -> FakeAI:
    return FakeAI()


@pytest.fixture
def client(config: Config, ai: FakeAI, empty_database: Path) -> Iterator[TestClient]:
    config.data_dir.mkdir()
    shutil.copy(empty_database, config.db_path)
    app = create_app(config, ai)
    with TestClient(app, base_url=config.url, raise_server_exceptions=False) as test_client:
        yield test_client
