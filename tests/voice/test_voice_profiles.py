from __future__ import annotations

import base64
import io
import math
import stat
import struct
import wave

import pytest
from fastapi.testclient import TestClient

from aidovox.app import create_app
from aidovox.config import Settings

CREDENTIALS = {"username": "synthetic-admin", "password": "synthetic-admin-password"}


def tone_wav(duration_ms: int = 1500, frequency: float = 440.0, amplitude: float = 0.3) -> bytes:
    rate = 16000
    frames = int(rate * duration_ms / 1000)
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        data = bytearray()
        for index in range(frames):
            value = int(amplitude * 32767 * math.sin(2 * math.pi * frequency * index / rate))
            value = max(-32768, min(32767, value))
            data += struct.pack("<h", value)
        handle.writeframes(bytes(data))
    return buffer.getvalue()


def encoded(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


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


def activate_fake_stt(client) -> None:
    client.put(
        "/api/voice/profiles/stt",
        json={"source_kind": "local_worker", "adapter": "fake_stt", "model_id": "synthetic"},
    )
    client.post("/api/voice/profiles/stt/test")
    client.post("/api/voice/profiles/stt/activate")


def create_profile(client) -> dict:
    response = client.post(
        "/api/voice/voices", json={"display_name": "Synthetic voice", "consent_confirmed": True}
    )
    assert response.status_code == 201
    return response.json()


def add_reference(client, profile_id, audio, transcript="synthetic transcript", locale="ru"):
    return client.post(
        f"/api/voice/voices/{profile_id}/references",
        json={
            "locale": locale,
            "format": "wav",
            "audio_base64": encoded(audio),
            "transcript": transcript,
        },
    )


def test_voice_profile_lifecycle(voice):
    app, client, account, settings = voice
    activate_fake_stt(client)
    profile = create_profile(client)
    assert profile["references"] == [] and profile["consent_confirmed"] is True

    added = add_reference(client, profile["id"], tone_wav()).json()
    reference = added["references"][0]
    assert reference["status"] == "draft" and reference["quality"]["ok"] is True
    assert reference["duration_ms"] == 1500

    assert client.post(f"/api/voice/voices/{profile['id']}/activate").status_code == 422

    verified = client.post(
        f"/api/voice/voices/{profile['id']}/references/{reference['id']}/verify"
    ).json()
    assert verified["status"] == "verified"

    activated = client.post(f"/api/voice/voices/{profile['id']}/activate").json()
    assert activated["active"] is True
    assert client.get("/api/voice/voices").json()[0]["active"] is True

    artifact = settings.artifact_dir / "voice" / profile["id"] / f"{reference['id']}.wav"
    assert artifact.is_file()
    assert stat.S_IMODE(artifact.stat().st_mode) == 0o600

    assert (
        client.delete(f"/api/voice/voices/{profile['id']}/references/{reference['id']}").status_code
        == 204
    )
    assert not artifact.exists()
    assert client.delete(f"/api/voice/voices/{profile['id']}").status_code == 204
    assert client.get("/api/voice/voices").json() == []


def test_reference_audio_endpoint(voice):
    _, client, _, _ = voice
    activate_fake_stt(client)
    profile = create_profile(client)
    reference = add_reference(client, profile["id"], tone_wav()).json()["references"][0]
    response = client.get(f"/api/voice/voices/{profile['id']}/references/{reference['id']}/audio")
    assert response.status_code == 200
    assert response.headers["content-type"] == "audio/wav"
    assert response.content[:4] == b"RIFF"


def test_voice_profile_quality_gate_and_bad_audio(voice):
    _, client, _, _ = voice
    activate_fake_stt(client)
    profile = create_profile(client)

    silent = add_reference(client, profile["id"], tone_wav(amplitude=0.0)).json()
    silent_reference = silent["references"][0]
    assert silent_reference["quality"]["ok"] is False
    assert "mostly_silence" in silent_reference["quality"]["issues"]
    verified = client.post(
        f"/api/voice/voices/{profile['id']}/references/{silent_reference['id']}/verify"
    ).json()
    assert verified["status"] == "failed"
    assert client.post(f"/api/voice/voices/{profile['id']}/activate").status_code == 422

    clipping = add_reference(client, profile["id"], tone_wav(amplitude=1.5)).json()
    assert "clipping" in clipping["references"][-1]["quality"]["issues"]

    bad = client.post(
        f"/api/voice/voices/{profile['id']}/references",
        json={"locale": "ru", "format": "wav", "audio_base64": encoded(b"not a wav")},
    )
    assert bad.status_code == 422
    assert bad.json()["detail"]["code"] == "invalid_audio"


def test_voice_profile_requires_consent(voice):
    _, client, _, _ = voice
    response = client.post(
        "/api/voice/voices", json={"display_name": "No consent", "consent_confirmed": False}
    )
    profile = response.json()
    assert profile["consent_confirmed"] is False
    assert client.post(f"/api/voice/voices/{profile['id']}/activate").status_code == 422
