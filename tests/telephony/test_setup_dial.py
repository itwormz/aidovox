"""First-run and outbound tests use synthetic providers and loopback media only."""

import asyncio
import socket

import httpx
from support import MODEL, ROOT, ROUTER, eventually, fictional_number, prepare

from aidovox.telephony.ami import AmiClient
from aidovox.telephony.audiosocket import TYPE_UUID, encode_frame
from aidovox.telephony.telnyx import TelnyxClient


def test_setup_preserves_working_profiles_on_failed_probe(fresh):
    state, c, account = fresh
    assert c.post(ROUTER, json={**MODEL, "confirm_paid_tests": False}).status_code == 422
    assert c.post(ROUTER, json=MODEL).json() == {"ok": True}
    profiles = c.get("/api/voice/profiles").json()
    # The decision model is optional and stays off until the administrator adds it.
    assert {p["component"] for p in profiles if p["active"]} == {"stt", "llm", "tts"}
    off = c.post("/api/voice/profiles/decision/deactivate", json={})
    assert off.status_code == 200 and not off.json()["active"]
    assert MODEL["token"] not in str(profiles)
    result = c.post(ROUTER, json={**MODEL, "stt": "different", "tts": "invalid"}).json()
    assert result == {"ok": False, "error": "model", "component": "tts"}
    assert c.get("/api/voice/profiles").json() == profiles
    assert not state.voice_profiles.has_active(account)
    assert any(
        v["component"] == "voice" and v["state"] == "ready"
        for v in c.get("/api/readiness").json()["components"]
    )


def test_telnyx_owned_number_active_profiles_and_isolation(monkeypatch):
    writes = []

    async def transport(self, request):
        resource = request.url.path.split("/")[-1]
        if request.method != "GET":
            writes.append(request.method)
            return httpx.Response(201, json={}, request=request)
        values = {
            "verified_numbers": [],
            "phone_numbers": [{"phone_number": fictional_number(99), "status": "active"}],
            "outbound_voice_profiles": [
                {"id": "off", "enabled": False},
                {"id": "ok", "enabled": True},
            ],
            "credential_connections": [{"connection_name": "aidovox-sip", "user_name": "old"}],
        }
        return httpx.Response(200, json={"data": values[resource]}, request=request)

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", transport)
    first = TelnyxClient("synthetic", installation="one")
    p = asyncio.run(first.plan())
    assert p.numbers == [fictional_number(99)] and list(p.profiles) == ["ok"]
    assert not p.connection_exists
    assert p.username != asyncio.run(TelnyxClient("synthetic", installation="two").plan()).username
    assert not writes
    assert asyncio.run(first.apply()).username == p.username
    assert writes == ["POST"]


def test_dial_checks_and_media(fresh, monkeypatch):
    state, c, account = fresh
    body = prepare(fresh, monkeypatch)
    for patch in (
        {"destination": fictional_number(0)},
        {"line_id": "missing"},
        {"confirm_paid_call": False},
    ):
        assert c.post(ROOT + "/dial", json={**body, **patch}).status_code in (409, 422)
    AmiClient.action.assert_not_awaited()
    r = c.post(ROOT + "/dial", json=body)
    assert r.status_code == 202, r.text
    key = r.json()["id"]
    assert c.post(ROOT + "/dial", json=body).status_code == 409
    assert c.put(ROOT + "/snapshot", json={"snapshot_id": None}).status_code == 409
    args = AmiClient.action.await_args
    assert args.args == ("Originate",)
    assert args.kwargs["Channel"] == f"PJSIP/{fictional_number(7)}@" + state.telephony.endpoint(
        account
    )
    assert args.kwargs["Data"].split(",")[0].replace("-", "") == key
    assert args.kwargs["CallerID"] == fictional_number(1)
    addr = state.runtime_server.sockets[0].getsockname()
    with socket.create_connection(addr, timeout=2) as sock:
        sock.sendall(encode_frame(TYPE_UUID, bytes(16)))
        assert sock.recv(32) == b""
    with socket.create_connection(addr, timeout=2) as sock:
        sock.sendall(encode_frame(TYPE_UUID, bytes.fromhex(key)))
        assert sock.recv(32)
        assert c.get(ROOT).json()["dial"]["state"] == "connected"
        assert c.post(ROOT + "/" + key + "/control", json={"action": "stop"}).status_code == 200
        while sock.recv(4096):
            pass
    eventually(lambda: not state.runtime_registry.busy)
    assert c.get("/api/attempts").json()[-1]["state"] == "finished"
    assert c.post(ROOT + "/dial", json=body).status_code == 409
    AmiClient.action.assert_awaited_once()


def test_cancel_only_the_pending_channel(fresh, monkeypatch):
    state, c, _ = fresh
    body = prepare(fresh, monkeypatch)
    key = c.post(ROOT + "/dial", json=body).json()["id"]
    AmiClient.command.return_value = ["PJSIP/other!other-id", "PJSIP/selected!" + key]
    assert c.post(ROOT + "/dial/" + key + "/cancel").status_code == 200
    assert AmiClient.action.await_args.kwargs == {"Channel": "PJSIP/selected"}
    assert not state.runtime_registry.busy
    assert c.get(ROOT).json()["dial"]["state"] == "cancelled"


def test_reject_early_dial(fresh, monkeypatch):
    _, c, _ = fresh
    body = prepare(fresh, monkeypatch, True)
    assert c.post(ROOT + "/dial", json=body).json()["detail"]["code"] == "outside_schedule"
    AmiClient.action.assert_not_awaited()
