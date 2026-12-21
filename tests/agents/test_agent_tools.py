"""Agent-facing preparation tools and the human-approved dial request flow."""

from __future__ import annotations

import socket

from fastapi.testclient import TestClient
from support import ROOT, eventually, fictional_number, prepare

from aidovox.telephony.audiosocket import TYPE_UUID, encode_frame

ALL_SCOPES = ["tasks:read", "tasks:write", "calls:start", "calls:control", "reports:read"]


def agent(app, web, scopes=ALL_SCOPES):
    key = web.post("/auth/admin/api-keys", json={"name": "Synthetic agent", "scopes": scopes})
    assert key.status_code == 201
    client = TestClient(app, client=("127.0.0.1", 9001))
    token = key.json()["token"]

    def call(name, arguments=None):
        return client.post(
            f"/api/agent/tools/{name}",
            json=arguments or {},
            headers={"Authorization": f"Bearer {token}"},
        )

    return call


ANSWERS = {
    "metadata": {"title": "Reschedule appointment"},
    "target": {"organization": "Synthetic Clinic", "phone_number": fictional_number(7)},
    "objective": {
        "primary": "Move the appointment to next week",
        "success_criteria": ["New date confirmed"],
        "acceptable_outcomes": ["Added to the waiting list"],
    },
    "identity": {"target_relationship": {"value": "patient"}},
    "authority": {"allowed_actions": ["request_information", "reschedule"]},
}


def test_brief_lists_questions_and_marks_draft_progress(instance):
    app, web, _account, _task, _snapshot = instance
    call = agent(app, web)
    brief = call("get_call_brief").json()
    topics = {t["topic"]: t for t in brief["topics"]}
    assert {"recipient", "goal", "identity", "facts", "authority", "timing", "result"} <= set(
        topics
    )
    assert any("request_dial" in step for step in brief["workflow"])
    paths = {i["path"] for t in brief["topics"] for i in t["items"]}
    assert {"target.phone_number", "objective.primary", "identity.ai_disclosure.mode"} <= paths

    incomplete = call("draft_call_task", {"answers": {"target": {"organization": "X"}}}).json()
    assert incomplete["saved"] is False
    assert {e["path"] for e in incomplete["errors"]} >= {"objective.success_criteria"}

    draft = call(
        "draft_call_task", {"answers": ANSWERS, "timezone": "Etc/UTC", "locale": "en"}
    ).json()
    assert draft["saved"] is True, draft
    task = draft["task"]
    doc = task["document"]
    assert doc["target"]["phone_number"] == fictional_number(7)
    assert doc["authority"]["requires_approval"] == [] and doc["disclosure"]["fields"] == []
    assert doc["runtime"]["dialogue_driver"] == "builtin_llm"
    states = {i["path"]: i["state"] for t in draft["brief"]["topics"] for i in t["items"]}
    assert states["target.phone_number"] == "answered"
    assert states["participants.represented_party.authority"] == "not_applicable"
    assert states["identity.ai_disclosure.mode"] == "default"

    updated = call(
        "update_call_task",
        {
            "task_id": task["id"],
            "expected_revision": task["revision"],
            "answers": {"conversation": {"required_questions": ["Is Tuesday possible?"]}},
        },
    ).json()
    assert updated["saved"] and updated["task"]["revision"] == task["revision"] + 1
    assert updated["task"]["document"]["target"]["organization"] == "Synthetic Clinic"
    stale = call(
        "update_call_task",
        {"task_id": task["id"], "expected_revision": task["revision"], "answers": {}},
    )
    assert stale.status_code == 409

    validated = call("validate_call_task", {"task_id": task["id"]}).json()
    assert len(validated["questions"]) == len(validated["issues"])
    assert all("ask" in q for q in validated["questions"])
    listed = call("list_call_tasks").json()["tasks"]
    assert any(t["id"] == task["id"] for t in listed)


def test_agent_drafts_a_call_from_a_ready_made_case(instance):
    app, web, _account, _task, _snapshot = instance
    call = agent(app, web)
    assert "list_call_cases" in " ".join(call("get_call_brief").json()["workflow"])
    cases = {case["id"]: case for case in call("list_call_cases", {"locale": "ru"}).json()["cases"]}
    parcel = cases["parcel_tracking"]
    assert parcel["title"] == "Где посылка по трек-номеру"
    assert [q["key"] for q in parcel["questions"][:2]] == ["organization", "phone_number"]

    answers = {"organization": "Example Post", "phone_number": fictional_number(8)}
    missing = call("draft_call_from_case", {"case_id": "parcel_tracking", "answers": answers})
    assert missing.status_code == 200
    assert missing.json() == {
        "saved": False,
        "fields": {"tracking": "required", "who": "required", "problem": "required"},
    }

    answers |= {"tracking": "SY123456789XX", "who": "carrier", "problem": "stuck"}
    draft = call(
        "draft_call_from_case",
        {"case_id": "parcel_tracking", "answers": answers, "locale": "en", "timezone": "Etc/UTC"},
    ).json()
    assert draft["saved"] is True, draft
    doc = draft["task"]["document"]
    assert doc["metadata"]["tags"] == ["case:parcel_tracking"]
    assert doc["context"]["facts"] == {"tracking": "SY123456789XX"}
    assert "open_case" in doc["authority"]["allowed_actions"]
    assert doc["target"]["phone_number"] == fictional_number(8)
    assert "questions" in draft["brief"]

    unknown = call("draft_call_from_case", {"case_id": "nothing", "answers": answers})
    assert unknown.status_code == 404


def test_people_listing_never_returns_values(instance):
    app, web, _account, _task, _snapshot = instance
    people = web.get("/api/people").json()
    owner = people[0]["id"]
    created = web.post(
        "/api/library/fields",
        json={
            "person_id": owner,
            "field_type": "custom_text",
            "label": "Work reference",
            "value": "synthetic-canary-value",
        },
    )
    assert created.status_code == 201, created.text
    call = agent(app, web)
    listing = call("list_people_and_data")
    assert listing.status_code == 200
    assert "synthetic-canary" not in listing.text
    labels = [f["label"] for p in listing.json()["people"] for f in p["fields"]]
    assert "Work reference" in labels
    lines = call("list_phone_lines").json()
    assert lines == {"lines": []}
    assert "can_call" in call("get_readiness").json()


def test_agent_requests_dial_and_human_places_the_call(fresh, monkeypatch):
    state, web, account = fresh
    body = prepare(fresh, monkeypatch)
    app = web.app
    call = agent(app, web)
    snapshot = body["snapshot_id"]

    reader = agent(app, web, ["tasks:read"])
    assert reader("request_dial", {"snapshot_id": snapshot}).status_code == 403

    first = call("request_dial", {"snapshot_id": snapshot, "reason": "User asked to call"})
    assert first.status_code == 200, first.text
    first_id = first.json()["request_id"]
    assert first.json()["review_path"] == f"/#preflight-{snapshot}"
    second = call("request_dial", {"snapshot_id": snapshot}).json()["request_id"]
    assert call("get_dial_request", {"request_id": first_id}).json()["state"] == "superseded"

    pending = web.get("/api/agents/dial-requests").json()["requests"]
    assert [r["request_id"] for r in pending] == [second]
    assert pending[0]["phone_number"] == fictional_number(7)
    assert pending[0]["agent"] == "Synthetic agent"
    assert pending[0]["reason"] == ""

    # The agent cannot dial: only the web session's dial endpoint places the call.
    assert (
        call("resolve_approval", {"call_id": "x", "approval_id": "y", "approved": True}).status_code
        == 403
    )
    dial = web.post(ROOT + "/dial", json=body)
    assert dial.status_code == 202, dial.text
    key = dial.json()["id"]
    view = call("get_dial_request", {"request_id": second}).json()
    assert view["state"] == "dialing" and view["call_id"] == key
    assert call("get_call_status", {"call_id": key}).json()["state"] == "dialing"
    assert call("get_call_result", {"call_id": key}).status_code == 409

    addr = state.runtime_server.sockets[0].getsockname()
    with socket.create_connection(addr, timeout=2) as sock:
        sock.sendall(encode_frame(TYPE_UUID, bytes.fromhex(key)))
        assert sock.recv(32)
        eventually(
            lambda: call("get_call_status", {"call_id": key}).json()["state"] == "in_progress"
        )
        status = call("get_call_status", {"call_id": key}).json()
        assert status["kind"] == "phone" and status["untrusted"] == ["transcript"]
        assert call("coach_call", {"call_id": key, "text": "Ask about Tuesday"}).json()["coached"]
        assert state.runtime_registry.get(key).coach_notes == ["Ask about Tuesday"]
        assert call("hangup_call", {"call_id": key}).json()["stopping"]
        while sock.recv(4096):
            pass
    eventually(lambda: not state.runtime_registry.busy)
    result = call("get_call_result", {"call_id": key}).json()
    assert result["state"] == "finished" and result["kind"] == "phone"
    assert call("hangup_call", {"call_id": key}).status_code == 409

    assert web.get("/api/agents/dial-requests").json()["requests"] == []
    journal = web.get("/api/agents/commands").json()["commands"]
    assert {"request_dial", "get_call_status", "hangup_call"} <= {c["tool"] for c in journal}
    assert all(c["key_name"] for c in journal)


def test_human_can_reject_a_dial_request(fresh, monkeypatch):
    _state, web, _account = fresh
    body = prepare(fresh, monkeypatch)
    call = agent(web.app, web)
    request_id = call("request_dial", {"snapshot_id": body["snapshot_id"]}).json()["request_id"]
    assert web.post(f"/api/agents/dial-requests/{request_id}/reject").status_code == 200
    assert web.post(f"/api/agents/dial-requests/{request_id}/reject").status_code == 404
    assert call("get_dial_request", {"request_id": request_id}).json()["state"] == "rejected"
