from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from careerpilot.app import create_app
from careerpilot.config import Config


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
def client(config: Config) -> Iterator[TestClient]:
    app = create_app(config)
    with TestClient(app, base_url=config.url, raise_server_exceptions=False) as test_client:
        yield test_client
