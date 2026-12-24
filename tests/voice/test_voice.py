from __future__ import annotations

import base64
import io
import json
import math
import stat
import struct
import wave

import pytest
from fastapi.testclient import TestClient

from aidovox.app import create_app
from aidovox.config import Settings

CREDENTIALS = {"username": "synthetic-admin", "password": "synthetic-admin-password"}
TOKEN = "synthetic-voice-secret-token"


def tone_wav(duration_ms: int = 800) -> bytes:
    rate = 16000
    frames = int(rate * duration_ms / 1000)
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        data = bytearray()
        for index in range(frames):
            value = int(0.3 * 32767 * math.sin(2 * math.pi * 440 * index / rate))
            data += struct.pack("<h", value)
        handle.writeframes(bytes(data))
    return buffer.getvalue()


@pytest.fixture
def voice(tmp_path):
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


def save(client, component, **values):
    payload = {"source_kind": "local_worker", "adapter": "fake_stt", "model_id": "synthetic"}
    payload.update(values)
    return client.put(f"/api/voice/profiles/{component}", json=payload)


def test_status_defaults_are_missing_without_leaking(voice):
    _, client, _, _ = voice
    report = client.get("/api/voice/status").json()
    assert report["context"] == "synthetic_test"
    assert [item["component"] for item in report["components"]] == ["stt", "llm", "tts"]
    assert all(item["state"] == "missing" for item in report["components"])
    assert all(item["health"]["code"] == "not_configured" for item in report["components"])
    assert report["end_to_end"] is None
    assert "token" not in json.dumps(report)


def test_save_profile_validates_source_and_keeps_token_write_only(voice):
    app, client, account, settings = voice
    view = save(client, "stt", adapter="fake_stt").json()
    assert view["state"] == "saved_untested" and view["credential_configured"] is False
    assert "token" not in view

    assert (
        save(client, "llm", source_kind="local_worker", base_url="http://127.0.0.1:9").status_code
        == 422
    )
    assert (
        save(
            client,
            "llm",
            source_kind="local_endpoint",
            adapter="fake_llm",
            base_url="http://example.invalid:9",
        ).status_code
        == 422
    )
    assert (
        save(
            client,
            "llm",
            source_kind="external_endpoint",
            adapter="openai_compatible",
            base_url="https://example.invalid",
        ).status_code
        == 422
    )
    assert (
        save(
            client,
            "llm",
            source_kind="local_worker",
            headers={"Authorization": "secret"},
        ).status_code
        == 422
    )

    saved = save(
        client,
        "llm",
        source_kind="external_endpoint",
        adapter="openai_compatible",
        base_url="https://example.invalid/v1",
        token=TOKEN,
    ).json()
    assert saved["credential_configured"] is True and saved["credential_hint"]
    assert TOKEN not in json.dumps(saved)

    row = app.state.database.connection.execute(
        "SELECT * FROM voice_component_profiles WHERE account_id = ? AND component = 'llm'",
        (account,),
    ).fetchone()
    assert TOKEN not in json.dumps(dict(row))
    assert row["credential_hint"] == saved["credential_hint"]

    secret = settings.secret_dir / "voice" / f"{account}.llm.token"
    assert secret.read_text() == TOKEN
    assert stat.S_IMODE(secret.stat().st_mode) == 0o600

    reopened = client.get("/api/voice/profiles").json()
    llm = next(item for item in reopened if item["component"] == "llm")
    assert llm["credential_configured"] is True
    assert TOKEN not in json.dumps(reopened)


def test_test_and_activate_profile_then_status_end_to_end(voice):
    _, client, _, _ = voice
    for component, adapter in (
        ("stt", "fake_stt"),
        ("llm", "fake_llm"),
        ("tts", "fake_tts"),
    ):
        assert save(client, component, adapter=adapter).status_code == 200
        status = client.post(f"/api/voice/profiles/{component}/test").json()
        assert status["state"] == "tested"
        assert status["health"]["ok"] is True
        assert status["capability"]["languages"] == ["ru", "en"]
        assert status["latency"]
        activated = client.post(f"/api/voice/profiles/{component}/activate").json()
        assert activated["active"] is True and activated["state"] == "active"
    report = client.get("/api/voice/status").json()
    assert all(item["active"] for item in report["components"])
    assert report["end_to_end"]["name"] == "turn"
    assert report["end_to_end"]["current_ms"] > 0


def test_status_windows_use_recorded_samples(voice):
    _, client, _, _ = voice
    assert save(client, "stt", adapter="fake_stt").status_code == 200
    client.post("/api/voice/profiles/stt/test")
    client.post("/api/voice/profiles/stt/test")
    report = client.get("/api/voice/status", params={"context": "recent_5m"}).json()
    assert report["context"] == "recent_5m"
    stt = next(item for item in report["components"] if item["component"] == "stt")
    assert stt["latency"][0]["name"] == "stt_final"
    assert stt["latency"][0]["current_ms"] == 120.0
    assert stt["latency"][0]["p95_ms"] == 120.0
    assert stt["latency"][0]["target_ms"] == 400.0
    current_call = client.get("/api/voice/status", params={"context": "current_call"}).json()
    stt_call = next(item for item in current_call["components"] if item["component"] == "stt")
    assert stt_call["latency"] == []


def test_loopback_requires_active_components(voice):
    _, client, _, _ = voice
    response = client.post(
        "/api/voice/loopback",
        json={"audio_base64": base64.b64encode(tone_wav()).decode("ascii"), "format": "wav"},
    )
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "stt_not_active"


def test_loopback_with_fake_active_components(voice):
    _, client, _, _ = voice
    for component, adapter in (("stt", "fake_stt"), ("llm", "fake_llm"), ("tts", "fake_tts")):
        assert save(client, component, adapter=adapter).status_code == 200
        assert client.post(f"/api/voice/profiles/{component}/test").status_code == 200
        assert client.post(f"/api/voice/profiles/{component}/activate").status_code == 200
    response = client.post(
        "/api/voice/loopback",
        json={"audio_base64": base64.b64encode(tone_wav()).decode("ascii"), "format": "wav"},
    )
    assert response.status_code == 200
    result = response.json()
    assert result["transcript"] == "synthetic transcript"
    assert result["reply"] == "synthetic reply"
    assert result["segments"] >= 1
    assert result["audio_base64"]
    assert result["total_ms"] >= 0


def test_readiness_reports_states_and_capabilities(voice):
    _, client, _, _ = voice
    report = client.get("/api/readiness").json()
    components = {item["component"]: item["state"] for item in report["components"]}
    assert components["core"] == "ready"
    assert components["telephony"] == "missing"
    assert components["privacy_defaults"] == "needs_choice"
    assert report["can_create_tasks"] is True and report["can_call"] is False
    for component, adapter in (("stt", "fake_stt"), ("llm", "fake_llm")):
        assert save(client, component, adapter=adapter).status_code == 200
        assert client.post(f"/api/voice/profiles/{component}/test").status_code == 200
        assert client.post(f"/api/voice/profiles/{component}/activate").status_code == 200
    updated_report = client.get("/api/readiness").json()
    updated = {item["component"]: item["state"] for item in updated_report["components"]}
    assert updated["stt"] == "placeholder" and updated["dialogue"] == "placeholder"
    assert updated_report["can_call"] is False


def test_activation_invalidates_fresh_preflights(voice):
    _, client, _, _ = voice
    task = client.post("/api/simulation-demo").json()
    preflight = client.post(f"/api/tasks/{task['id']}/preflight").json()
    snapshot_id = preflight["snapshot"]["id"]
    assert client.get(f"/api/preflights/{snapshot_id}").status_code == 200
    assert save(client, "stt", adapter="fake_stt").status_code == 200
    assert client.post("/api/voice/profiles/stt/test").status_code == 200
    assert client.post("/api/voice/profiles/stt/activate").status_code == 200
    assert client.get(f"/api/preflights/{snapshot_id}").status_code == 409


def test_readiness_warns_for_remote_llm(voice):
    app, client, account, _ = voice
    with app.state.database.transaction() as connection:
        connection.execute(
            "INSERT INTO voice_component_profiles"
            "(account_id, component, source_kind, adapter, model_id, timeout_seconds, headers, "
            "state, active, created_at, updated_at) "
            "VALUES (?, 'llm', 'external_endpoint', 'openai_compatible', 'synthetic', 30, '{}', "
            "'active', 1, 'now', 'now')",
            (account,),
        )
    report = client.get("/api/readiness").json()
    assert "remote_llm_data_boundary" in report["warnings"]
    components = {item["component"]: item["state"] for item in report["components"]}
    assert components["llm"] == "active"


def test_unsupported_adapter_fails_without_exposing_details(voice):
    _, client, _, _ = voice
    assert save(client, "tts", adapter="unknown_tts").status_code == 200
    status = client.post("/api/voice/profiles/tts/test").json()
    assert status["state"] == "failed"
    assert status["health"] == {"ok": False, "code": "unsupported_source", "latency_ms": None}
    assert status["capability"] is None and status["latency"] == []
    assert client.post("/api/voice/profiles/tts/activate").status_code == 422


def test_voice_settings_require_human_administrator_and_csrf(voice):
    app, client, account, _ = voice
    assert client.get("/api/voice/status").status_code == 200
    key = client.post(
        "/auth/admin/api-keys", json={"name": "synthetic", "scopes": ["reports:read"]}
    ).json()
    del client.headers["X-CSRF-Token"]
    client.cookies.clear()
    bearer = {"Authorization": f"Bearer {key['token']}"}
    assert client.get("/api/voice/status", headers=bearer).status_code == 403
    assert (
        client.put(
            "/api/voice/profiles/stt",
            json={"source_kind": "local_worker", "adapter": "fake_stt", "model_id": "synthetic"},
            headers=bearer,
        ).status_code
        == 403
    )


def test_a_synthesis_server_without_a_voice_name_is_a_ready_voice(voice):
    app, client, account, _ = voice

    def state() -> str:
        report = client.get("/api/readiness").json()
        return next(c["state"] for c in report["components"] if c["component"] == "voice")

    assert state() == "missing"
    with app.state.database.transaction() as connection:
        connection.execute(
            "INSERT INTO voice_component_profiles(account_id, component, source_kind, adapter, "
            "model_id, base_url, timeout_seconds, state, active, created_at, updated_at) VALUES "
            "(?, 'tts', 'local_endpoint', 'openai_compatible', 'm', 'http://127.0.0.1:9/v1', 30, "
            "'active', 1, 'c', 'u')",
            (account,),
        )
    assert state() == "ready"
