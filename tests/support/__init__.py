"""Plain helpers shared by test modules: synthetic numbers, polling, call setup."""

import time
from unittest.mock import AsyncMock

import pytest

from aidovox.telephony.ami import AmiClient


def fictional_number(suffix):
    return f"+1202{555:03}01{suffix:02}"


ROOT = "/api/calls/runtime"
ROUTER = "/api/voice/openrouter"
MODEL = dict(
    stt="speech-in",
    llm="chat",
    tts="speech-out",
    voice="demo",
    token="synthetic-router-token",
    confirm_paid_tests=True,
)


def eventually(predicate):
    for _ in range(100):
        if predicate():
            return
        time.sleep(0.025)
    pytest.fail("state transition timed out")


def prepare(fresh, monkeypatch, expired=False):
    state, c, account = fresh
    assert c.post(ROUTER, json=MODEL).json()["ok"]
    assert (
        c.put(
            "/api/telephony/profile",
            json=dict(
                name="Demo",
                host="sip.example.invalid",
                username="demo",
                password="synthetic",
                caller_id=fictional_number(1),
            ),
        ).status_code
        == 200
    )
    line = c.get("/api/telephony/lines").json()[0]
    endpoint = state.telephony.endpoint(account)
    monkeypatch.setattr(
        AmiClient,
        "command",
        AsyncMock(return_value=[endpoint + "-registration/sip:example.invalid Registered"]),
    )
    monkeypatch.setattr(AmiClient, "action", AsyncMock(return_value={"Response": "Success"}))

    async def silence(*_args):
        yield bytes(960)

    monkeypatch.setattr(state.voice, "synthesize_stream", silence)
    eventually(lambda: state.runtime_server is not None)
    assert c.get("/api/readiness").json()["can_call"]
    task = c.post("/api/simulation-demo").json()
    doc = task["document"]
    doc["schedule"]["allowed_window"]["days"] = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
    if expired:
        doc["schedule"]["not_before"] = doc["schedule"]["expires_at"]
    doc["target"]["phone_number"] = fictional_number(7)
    path = "/api/tasks/" + task["id"]
    assert (
        c.put(path, json={"expected_revision": task["revision"], "document": doc}).status_code
        == 200
    )
    sid = c.post(path + "/preflight").json()["snapshot"]["id"]
    assert c.post("/api/preflights/" + sid + "/confirm").status_code == 200
    assert c.put(ROOT + "/snapshot", json={"snapshot_id": sid}).status_code == 200
    return dict(
        snapshot_id=sid,
        line_id=line["id"],
        destination=doc["target"]["phone_number"],
        confirm_paid_call=True,
    )
