"""Fixtures shared across test folders: a bootstrapped app with a signed-in admin."""

import pytest
from fastapi.testclient import TestClient
from support import MODEL

from aidovox.app import create_app
from aidovox.config import Settings
from aidovox.voice.adapters import OpenAICompatibleAdapter
from aidovox.voice.contracts import Health, ProbeResult


@pytest.fixture
def instance(tmp_path):
    settings = Settings(
        data_dir=tmp_path, secret_dir=tmp_path / "secrets", artifact_dir=tmp_path / "artifacts"
    )
    app = create_app(settings)
    with TestClient(app, client=("127.0.0.1", 9000)) as client:
        token = app.state.auth.bootstrap_path.read_text()
        credentials = {"username": "synthetic-admin", "password": "synthetic-admin-password"}
        assert (
            client.post("/auth/bootstrap", json={**credentials, "setup_token": token}).status_code
            == 201
        )
        login = client.post("/auth/login", json=credentials).json()
        client.headers["X-CSRF-Token"] = login["csrf_token"]
        task = client.post("/api/simulation-demo").json()
        preview = client.post(f"/api/tasks/{task['id']}/preflight").json()
        snapshot_id = preview["snapshot"]["id"]
        yield app, client, login["account"]["id"], task, snapshot_id


@pytest.fixture
def fresh(tmp_path, monkeypatch):
    monkeypatch.setenv("AIDOVOX_ASTERISK_CONFIG_DIR", str(tmp_path / "pbx"))
    monkeypatch.setenv("AIDOVOX_AUDIOSOCKET_HOST", "core")
    app = create_app(
        Settings(
            data_dir=tmp_path,
            artifact_dir=tmp_path / "artifacts",
            secret_dir=tmp_path / "secrets",
            runtime_enabled=True,
            runtime_host="127.0.0.1",
            runtime_port=0,
        )
    )
    with TestClient(app, client=("127.0.0.1", 9000)) as client:
        auth = dict(username="test-admin", password="test-admin-password")
        assert (
            client.post(
                "/auth/bootstrap",
                json={**auth, "setup_token": app.state.auth.bootstrap_path.read_text()},
            ).status_code
            == 201
        )
        login = client.post("/auth/login", json=auth).json()
        client.headers["X-CSRF-Token"] = login["csrf_token"]

        async def probe(adapter):
            assert adapter.token == MODEL["token"]
            ok = adapter.profile.model_id != "invalid"
            return ProbeResult(health=Health(ok=ok, code="ok" if ok else "model"))

        monkeypatch.setattr(OpenAICompatibleAdapter, "probe", probe)
        yield app.state, client, login["account"]["id"]
