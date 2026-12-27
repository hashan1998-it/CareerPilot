import logging
import re

import pytest
from fastapi.testclient import TestClient

from careerpilot.app import create_app
from careerpilot.config import BUILD, Config

SETTINGS = {
    "theme": "dark",
    "discovery_interval_hours": 6,
    "ai_enabled": False,
    "ai_daily_limit": 7,
}
DEFAULTS = {
    "theme": "system",
    "discovery_interval_hours": 4,
    "ai_enabled": False,
    "ai_daily_limit": 20,
}


def test_health_reports_database_and_schema(client):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {
        "app": "careerpilot",
        "version": "0.1.0",
        "build": BUILD,
        "status": "ok",
        "database": "ok",
        "schema_revision": "0004",
    }


def test_health_is_degraded_when_the_database_is_unusable(client):
    with client.app.state.engine.begin() as connection:
        connection.exec_driver_sql("DROP TABLE settings")
    response = client.get("/api/v1/health")
    assert response.status_code == 503
    assert response.json()["database"] == "unavailable"


def test_settings_survive_a_new_app_instance(config: Config):
    for expected in (DEFAULTS, SETTINGS):
        with TestClient(create_app(config), base_url=config.url) as client:
            assert client.get("/api/v1/settings").json() == expected
            assert client.put("/api/v1/settings", json=SETTINGS).json() == SETTINGS


@pytest.mark.parametrize(
    "body",
    [
        {"theme": "purple"},
        {"discovery_interval_hours": 0},
        {"discovery_interval_hours": 169},
        {"unknown": 1},
    ],
)
def test_invalid_settings_are_rejected_and_not_saved(client, body):
    response = client.put("/api/v1/settings", json=body)
    assert response.status_code == 422
    assert response.json()["code"] == "invalid_input"
    assert client.get("/api/v1/settings").json()["theme"] == "system"


def test_validation_errors_do_not_echo_submitted_values(client):
    response = client.put("/api/v1/settings", json={"theme": "synthetic-private-value"})
    assert "synthetic-private-value" not in response.text


def test_unknown_api_path_uses_the_error_envelope(client):
    response = client.get("/api/v1/nope")
    assert response.status_code == 404
    assert response.json().keys() == {"code", "message", "details"}


def test_unexpected_errors_hide_details(client, caplog):
    @client.app.get("/api/v1/boom")
    def boom():
        raise RuntimeError("synthetic-private-value")

    # Routes match in order, so move the new one ahead of the interface catch-all.
    client.app.router.routes.insert(0, client.app.router.routes.pop())
    with caplog.at_level(logging.ERROR, logger="careerpilot"):
        response = client.get("/api/v1/boom")
    assert response.status_code == 500
    assert response.json()["code"] == "internal_error"
    assert "RuntimeError" in caplog.text
    assert "synthetic-private-value" not in response.text + "".join(
        r.getMessage() for r in caplog.records if r.name.startswith("careerpilot")
    )


@pytest.mark.parametrize("host", ["evil.example", "127.0.0.1", "127.0.0.1:9999", "0.0.0.0:8765"])
def test_wrong_host_is_blocked(client, host):
    assert client.get("/api/v1/health", headers={"host": host}).status_code == 403


@pytest.mark.parametrize(
    "headers",
    [
        {"origin": "https://evil.example"},
        {"origin": "null"},
        {"origin": "http://localhost:5173"},
        {"sec-fetch-site": "cross-site"},
        {"sec-fetch-site": "same-site"},
    ],
)
def test_cross_site_writes_are_blocked(client, headers):
    assert client.put("/api/v1/settings", json=SETTINGS, headers=headers).status_code == 403
    assert client.get("/api/v1/settings").json()["theme"] == "system"


@pytest.mark.parametrize("origin", ["http://127.0.0.1:8765", "http://localhost:8765"])
def test_own_origin_can_write(client, origin):
    response = client.put("/api/v1/settings", json=SETTINGS, headers={"origin": origin})
    assert response.status_code == 200


def test_every_response_has_security_headers(client):
    for path, host in (("/", None), ("/api/v1/nope", None), ("/", "evil.example")):
        headers = client.get(path, headers={"host": host} if host else {}).headers
        assert "default-src 'self'" in headers["content-security-policy"]
        assert headers["x-content-type-options"] == "nosniff"


def test_each_page_load_gets_its_own_style_nonce(client):
    seen = set()
    for _ in range(2):
        response = client.get("/")
        nonce = re.search(r'name="csp-nonce" content="([^"]+)"', response.text)[1]
        policy = response.headers["content-security-policy"]
        assert f"'nonce-{nonce}'" in policy
        assert "unsafe" not in policy
        assert "script-src" not in policy  # Scripts fall back to default-src 'self'.
        assert response.headers["cache-control"] == "no-store"
        seen.add(nonce)
    assert len(seen) == 2


def test_interface_is_served_for_app_routes(client):
    for path in ("/", "/jobs/12"):
        assert "synthetic interface" in client.get(path).text
    assert client.get("/assets/app.js").text == "1"


@pytest.mark.parametrize(
    "path", ["/..%2fsecret.txt", "/assets/..%2f..%2fsecret.txt", "/assets/%2e%2e/%2e%2e/secret.txt"]
)
def test_files_outside_the_interface_are_not_served(client, path):
    assert "private" not in client.get(path).text


def test_missing_build_is_explained(tmp_path):
    config = Config(data_dir=tmp_path / "data", static_dir=tmp_path / "missing")
    with TestClient(create_app(config), base_url=config.url) as client:
        response = client.get("/")
        assert response.status_code == 503
        assert "setup.cmd" in response.text
        assert client.get("/api/v1/health").status_code == 200


def test_openapi_is_generated(client):
    assert "/api/v1/settings" in client.get("/api/v1/openapi.json").json()["paths"]
