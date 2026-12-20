from __future__ import annotations

import stat

import pytest
from fastapi.testclient import TestClient

from aidovox.app import create_app
from aidovox.config import Settings
from aidovox.results.artifacts import ArtifactError

CREDENTIALS = {"username": "synthetic-admin", "password": "synthetic-admin-password"}


@pytest.fixture
def artifacts(tmp_path):
    settings = Settings(
        data_dir=tmp_path, secret_dir=tmp_path / "secrets", artifact_dir=tmp_path / "artifacts"
    )
    app = create_app(settings)
    with TestClient(app, client=("127.0.0.1", 9000)) as client:
        setup_token = app.state.auth.bootstrap_path.read_text()
        assert (
            client.post(
                "/auth/bootstrap", json={**CREDENTIALS, "setup_token": setup_token}
            ).status_code
            == 201
        )
        login = client.post("/auth/login", json=CREDENTIALS).json()
        client.headers["X-CSRF-Token"] = login["csrf_token"]
        yield app, client, login["account"]["id"], settings


def test_duration_artifact_expires_and_is_swept(artifacts):
    app, _, account, settings = artifacts
    manager = app.state.artifacts
    now = {"value": 1000.0}
    manager.clock = lambda: now["value"]
    artifact_id = manager.store(account, "transcript", b"hello", "duration", ttl_seconds=60)
    assert artifact_id is not None
    assert manager.read(account, artifact_id) == b"hello"
    path = settings.artifact_dir / "artifacts" / account / artifact_id
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    now["value"] = 1061.0
    assert manager.sweep_expired() == 1
    assert not path.exists()
    with pytest.raises(ArtifactError):
        manager.read(account, artifact_id)


def test_until_deleted_and_discard_policies(artifacts):
    app, _, account, _ = artifacts
    manager = app.state.artifacts
    kept = manager.store(account, "result", b"x", "until_deleted")
    assert manager.read(account, kept) == b"x"
    assert manager.sweep_expired() == 0
    assert manager.store(account, "audio", b"y", "discard_after_call") is None
    with pytest.raises(ArtifactError):
        manager.store(account, "audio", b"y", "duration")
    manager.delete(account, kept)
    assert manager.list(account) == []


def test_artifact_api_lists_and_deletes(artifacts):
    app, client, account, _ = artifacts
    artifact_id = app.state.artifacts.store(account, "result", b"z", "until_deleted")
    listed = client.get("/api/artifacts").json()
    assert any(item["id"] == artifact_id for item in listed)
    assert client.delete(f"/api/artifacts/{artifact_id}").status_code == 204
    assert client.get("/api/artifacts").json() == []
