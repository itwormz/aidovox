from __future__ import annotations

import asyncio
import json
import stat
from array import array

import pytest
from fastapi.testclient import TestClient

from aidovox.app import create_app
from aidovox.config import Settings
from aidovox.telephony.ami import AmiClient
from aidovox.telephony.audiosocket import (
    TYPE_DTMF,
    TYPE_PCM_8K,
    TYPE_TERMINATE,
    TYPE_UUID,
    FrameBuffer,
    MediaSession,
    encode_frame,
    pcm_frames,
    resample_pcm16,
)
from aidovox.telephony.media import MediaSupervisor, model_to_telephony, telephony_to_model
from aidovox.telephony.pjsip import GenericSipProfile, write_pjsip_configs
from aidovox.telephony.telnyx import TelnyxClient, TelnyxError

CREDENTIALS = {"username": "synthetic-admin", "password": "synthetic-admin-password"}


@pytest.fixture
def telephony(tmp_path):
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


def test_pjsip_config_separates_secret(tmp_path):
    profile = GenericSipProfile(
        name="aidovox",
        host="sip.example.invalid",
        port=5060,
        username="synthetic-user",
        caller_id="synthetic-caller-id",
    )
    paths = write_pjsip_configs(tmp_path, profile, "synthetic-sip-secret")
    main = paths["pjsip"].read_text()
    secrets = paths["secrets"].read_text()
    assert "synthetic-sip-secret" not in main
    assert '#include "pjsip_secrets.conf"' in main
    assert "send_pai=yes" in main and "send_rpid=yes" in main
    assert "from_user=synthetic-caller-id" in main
    assert "synthetic-sip-secret" in secrets
    assert stat.S_IMODE(paths["secrets"].stat().st_mode) == 0o600
    assert stat.S_IMODE(paths["pjsip"].stat().st_mode) == 0o600
    write_pjsip_configs(tmp_path, profile, "other-secret")
    assert "other-secret" in paths["secrets"].read_text()


def test_audiosocket_frames_and_session_state():
    payload = (
        encode_frame(TYPE_UUID, bytes(16))
        + encode_frame(TYPE_DTMF, b"5")
        + encode_frame(TYPE_PCM_8K, b"\x01\x00" * 160)
        + encode_frame(TYPE_TERMINATE)
    )
    buffer = FrameBuffer()
    frames = buffer.feed(payload[:5]) + buffer.feed(payload[5:])
    assert [frame_type for frame_type, _ in frames] == [
        TYPE_UUID,
        TYPE_DTMF,
        TYPE_PCM_8K,
        TYPE_TERMINATE,
    ]
    session = MediaSession(now=lambda: 100.0)
    for frame_type, body in frames:
        session.handle(frame_type, body)
    assert session.uuid == "00" * 16
    assert session.dtmf == ["5"]
    assert len(session.inbound) == 320
    assert session.terminated
    session.heartbeat()
    assert not session.expired()
    session.now = lambda: 103.0
    assert session.expired()


def test_resample_and_pcm_frames():
    samples = array("h", [1000] * 160)
    assert len(resample_pcm16(samples, 8000, 16000)) == 320
    assert abs(len(resample_pcm16(resample_pcm16(samples, 8000, 16000), 16000, 8000)) - 160) <= 1
    frames = pcm_frames(array("h", [0] * 100))
    assert len(frames) == 1 and len(frames[0]) == 320


def test_media_supervisor_expires_without_heartbeat():
    clock = {"value": 100.0}
    supervisor = MediaSupervisor(timeout=2.0, now=lambda: clock["value"])
    session = MediaSession(now=lambda: clock["value"])
    supervisor.register("call-1", session)
    assert supervisor.active() == 1 and supervisor.expired() == []
    clock["value"] = 103.0
    assert supervisor.expired() == ["call-1"]
    supervisor.heartbeat("call-1")
    assert supervisor.expired() == []
    supervisor.drop("call-1")
    assert supervisor.active() == 0


def test_telephony_model_bridge_resamples_and_frames():
    pcm_8k = b"\x01\x00" * 160
    model = telephony_to_model(pcm_8k)
    assert len(model) == 320
    frames = model_to_telephony(model)
    assert len(frames) == 1 and len(frames[0]) == 320


def test_ami_client_parses_command_output():
    async def scenario():
        async def handle(reader, writer):
            writer.write(b"Asterisk Call Manager/5.0\r\n")
            await writer.drain()
            await _read_block(reader)
            writer.write(b"Response: Success\r\nMessage: Authentication accepted\r\n\r\n")
            await writer.drain()
            await _read_block(reader)
            writer.write(
                b"Response: Follows\r\n"
                b"Output: aidovox/sip:sip.example.invalid Registered\r\n"
                b"Output: --END COMMAND--\r\n\r\n"
            )
            await writer.drain()

        async def _read_block(reader):
            while True:
                line = await reader.readline()
                if line in (b"", b"\r\n", b"\n"):
                    return

        server = await asyncio.start_server(handle, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        async with server:
            client = AmiClient("127.0.0.1", port, "user", "secret")
            return await client.command("pjsip show registrations")

    output = asyncio.run(scenario())
    assert any("Registered" in line for line in output)


def test_ami_originate_hangup_and_playdtmf(telephony):
    app, _, _, settings = telephony
    (settings.secret_dir / "asterisk-ami-username").write_text("aidovox")
    (settings.secret_dir / "asterisk-ami-secret").write_text("local-test-only")

    async def scenario():
        async def read_block(reader):
            fields: dict[str, str] = {}
            while True:
                line = await reader.readline()
                if line in (b"", b"\r\n", b"\n"):
                    return fields
                key, separator, value = line.decode().rstrip("\r\n").partition(":")
                if separator:
                    fields[key] = value.strip()

        async def handle(reader, writer):
            writer.write(b"Asterisk Call Manager/11.0.0\r\n")
            await writer.drain()
            while True:
                fields = await read_block(reader)
                if not fields:
                    return
                if fields.get("Action") == "Logoff":
                    return
                if fields.get("Action") == "PlayDTMF":
                    digits.append((fields["Channel"], fields["Digit"], fields["Duration"]))
                writer.write(b"Response: Success\r\nMessage: accepted\r\n\r\n")
                await writer.drain()

        server = await asyncio.start_server(handle, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        async with server:
            service = app.state.telephony
            service.ami_host, service.ami_port = "127.0.0.1", port
            return (
                await service.originate("Local/s@test", "Milliwatt"),
                await service.hangup("Local/s@test"),
                await service.play_dtmf("Local/s@test", "5"),
                await service.send_dtmf("call-id", "1#", gap=0),
            )

    digits: list[tuple[str, str, str]] = []
    originate, hangup, dtmf, _ = asyncio.run(scenario())
    assert originate["status"] == "Success"
    assert hangup["status"] == "Success"
    assert dtmf["status"] == "Success"
    assert digits == [
        ("Local/s@test", "5", "250"),
        ("call-id", "1", "250"),
        ("call-id", "#", "250"),
    ]


def test_sip_profile_is_write_only_and_registration_defaults(telephony):
    _, client, account, settings = telephony
    assert client.get("/api/telephony/profile").json()["credential_configured"] is False
    saved = client.put(
        "/api/telephony/profile",
        json={
            "name": "aidovox",
            "host": "sip.example.invalid",
            "port": 5060,
            "username": "synthetic-user",
            "caller_id": "synthetic-caller-id",
            "transport": "udp",
            "codecs": ["alaw", "ulaw"],
            "password": "synthetic-sip-secret",
        },
    ).json()
    assert saved["credential_configured"] is True and saved["active"] is True
    assert "synthetic-sip-secret" not in json.dumps(saved)
    directory = settings.artifact_dir / "asterisk" / account
    assert "synthetic-sip-secret" not in (directory / "pjsip.conf").read_text()
    assert "synthetic-sip-secret" in (directory / "pjsip_secrets.conf").read_text()
    assert client.get("/api/telephony/registration").json()["state"] == "not_configured"


def test_managed_asterisk_config_follows_saved_profile(telephony, tmp_path):
    app, client, _, _ = telephony
    directory = tmp_path / "asterisk"
    app.state.telephony.configure_managed_asterisk(directory)
    assert stat.S_IMODE((directory / "manager.conf").stat().st_mode) == 0o600
    payload = {
        "name": "synthetic",
        "host": "sip.example.invalid",
        "username": "synthetic-user",
        "caller_id": "synthetic-caller-id",
        "password": "synthetic-sip-secret",
    }
    assert client.put("/api/telephony/profile", json=payload).status_code == 200
    config = directory / "pjsip.conf"
    assert stat.S_IMODE(config.stat().st_mode) == 0o600
    assert "password=synthetic-sip-secret" in config.read_text()
    assert client.delete("/api/telephony/profile").status_code == 204
    assert not config.exists()


def test_telnyx_plan_respects_explicit_selection(monkeypatch):
    async def collect(_self, _client):
        return (
            [{"phone_number": "first"}, {"phone_number": "second"}],
            [{"id": "p1"}, {"id": "p2", "name": "Second profile"}],
            [],
        )

    monkeypatch.setattr(TelnyxClient, "_collect", collect)
    client = TelnyxClient("synthetic-token")
    plan = asyncio.run(client.plan("second", "p2"))
    assert plan.caller_id == "second" and plan.outbound_profile_id == "p2"
    assert plan.numbers == ["first", "second"]
    assert plan.profiles["p2"] == "Second profile"
    with pytest.raises(TelnyxError):
        asyncio.run(client.apply("second", "unavailable"))


def test_outgoing_lines_keep_separate_credentials_and_activate_selected_scenario(telephony):
    from aidovox.calls.voice_runtime import RuntimeCoordinator

    app, client, account, settings = telephony
    for name in ("personal", "work"):
        payload = {
            "name": name,
            "caller_id": name,
            "host": "sip.example.invalid",
            "username": name,
            "password": "synthetic-secret-" + name,
        }
        assert client.put("/api/telephony/profile", json=payload).status_code == 200
    lines = client.get("/api/telephony/lines").json()
    assert len(lines) == 2 and "synthetic-secret" not in str(lines)
    first, second = lines
    assert first["default"] and second["active"]
    assert client.post("/api/telephony/lines/" + second["id"] + "/default").status_code == 200
    task = client.post("/api/simulation-demo").json()
    task["document"]["runtime"]["telephony_profile"] = first["id"]
    path = "/api/tasks/" + task["id"]
    assert (
        client.put(
            path, json={"expected_revision": task["revision"], "document": task["document"]}
        ).status_code
        == 200
    )
    sid = client.post(path + "/preflight").json()["snapshot"]["id"]
    root = "/api/calls/runtime/snapshot"
    app.state.runtime_coordinator = RuntimeCoordinator(
        None, app.state.tasks, app.state.identity_vault, account
    )
    assert client.put(root, json={"snapshot_id": sid}).status_code == 409
    assert client.post("/api/preflights/" + sid + "/confirm").status_code == 200
    assert client.put(root, json={"snapshot_id": sid}).status_code == 200
    assert client.get("/api/telephony/profile").json()["caller_id"] == "personal"
    config = (settings.artifact_dir / "asterisk" / account / "pjsip_secrets.conf").read_text()
    assert "synthetic-secret-personal" in config and "synthetic-secret-work" not in config
    assert client.get("/api/telephony/lines").json()[0]["id"] == second["id"]
