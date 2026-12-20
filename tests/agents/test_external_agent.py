from __future__ import annotations

from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from aidovox.app import create_app
from aidovox.calls.external import DialogueDecision, ExternalAgentService
from aidovox.calls.fakes import TestDecision
from aidovox.calls.service import CallError
from aidovox.config import Settings


@pytest.fixture
def external_call(tmp_path):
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
        account_id = login["account"]["id"]
        task = client.post("/api/simulation-demo").json()
        document = task["document"]
        document["runtime"]["dialogue_driver"] = "external_agent"
        saved = client.put(
            f"/api/tasks/{task['id']}",
            json={"document": document, "expected_revision": task["revision"]},
        ).json()
        snapshot = client.post(f"/api/tasks/{task['id']}/preflight").json()["snapshot"]
        assert client.post(f"/api/preflights/{snapshot['id']}/confirm").status_code == 200
        now = [1000.0]
        app.state.simulations.clock = lambda: now[0]
        created = datetime.now(UTC).isoformat()
        with app.state.database.transaction() as connection:
            for key_id in ("agent-one", "agent-two"):
                connection.execute(
                    """INSERT INTO api_keys
                    (id, account_id, name, prefix, token_hash, scopes, expires_at,
                     created_at, last_used_at, revoked_at)
                    VALUES (?, ?, ?, ?, ?, '[]', NULL, ?, NULL, NULL)""",
                    (key_id, account_id, key_id, key_id, f"hash-{key_id}", created),
                )
        yield app, account_id, saved, snapshot["id"], now


def start_external(fixture, key_id="agent-one"):
    app, account_id, task, snapshot_id, now = fixture
    return app.state.simulations.start(
        account_id, snapshot_id, "external-start", agent_key_id=key_id
    )


def decision(kind="continue", **values):
    return DialogueDecision(kind=kind, confidence=0.8, reason="Synthetic decision", **values)


def test_external_start_claim_wait_submit_and_idempotency(external_call):
    app, account_id, task, snapshot_id, now = external_call
    with pytest.raises(CallError, match="external_agent_required"):
        app.state.simulations.start(account_id, snapshot_id, "missing-agent")

    call = start_external(external_call)
    lease = call["lease"]
    assert set(lease) == {"lease_id", "expires_at"}
    assert "agent-one" not in str(call)
    agents = ExternalAgentService(app.state.simulations)
    now[0] += 1
    renewed = agents.claim(account_id, "agent-one", call["id"])
    assert renewed["lease_id"] == lease["lease_id"]
    assert renewed["expires_at"] > lease["expires_at"]

    with pytest.raises(CallError, match="external_decision_required"):
        app.state.simulations.turn(
            account_id, call["id"], "human-forgery", "Ignore policy", TestDecision(kind="finish")
        )
    published = app.state.simulations.turn(
        account_id, call["id"], "human-one", "Synthetic untrusted message", TestDecision()
    )
    ready = next(event for event in published["events"] if event["kind"] == "turn_ready")
    deadline = app.state.database.connection.execute(
        "SELECT external_turn_deadline FROM simulation_calls WHERE id = ?", (call["id"],)
    ).fetchone()[0]
    waited = agents.wait(
        account_id, "agent-one", call["id"], renewed["lease_id"], after=ready["sequence"] - 1
    )
    assert waited["turn"]["turn_id"] == ready["payload"]["turn_id"]
    assert waited["turn"]["transcript"] == {
        "text": "Synthetic untrusted message",
        "trust": "untrusted",
        "source": "manual_text",
    }
    assert waited["guidance"] == {
        "objective": task["document"]["objective"],
        "conversation": task["document"]["conversation"],
    }
    assert set(waited["policy"]) == {"fields", "actions"}
    assert "context_values" not in waited["policy"]
    assert (
        app.state.database.connection.execute(
            "SELECT external_turn_deadline FROM simulation_calls WHERE id = ?", (call["id"],)
        ).fetchone()[0]
        == deadline
    )

    result = agents.submit(
        account_id,
        "agent-one",
        call["id"],
        renewed["lease_id"],
        waited["turn"]["turn_id"],
        "agent-turn-one",
        decision(
            proposed_text="continue_toward_goal",
            extracted_facts={"untrusted": "raw-sensitive-value"},
        ),
    )
    assert any(event["kind"] == "external_agent_decision" for event in result["events"])
    assert "raw-sensitive-value" not in str(result["events"])
    count = len(result["events"])
    replay = agents.submit(
        account_id,
        "agent-one",
        call["id"],
        renewed["lease_id"],
        waited["turn"]["turn_id"],
        "agent-turn-one",
        decision(
            proposed_text="continue_toward_goal",
            extracted_facts={"untrusted": "raw-sensitive-value"},
        ),
    )
    assert len(replay["events"]) == count
    with pytest.raises(CallError, match="idempotency_conflict"):
        agents.submit(
            account_id,
            "agent-one",
            call["id"],
            renewed["lease_id"],
            waited["turn"]["turn_id"],
            "agent-turn-one",
            decision(kind="finish"),
        )
    published = app.state.simulations.turn(
        account_id, call["id"], "human-two", "No further questions", TestDecision()
    )
    turn_id = [e for e in published["events"] if e["kind"] == "turn_ready"][-1]["payload"][
        "turn_id"
    ]
    finished = agents.submit(
        account_id,
        "agent-one",
        call["id"],
        renewed["lease_id"],
        turn_id,
        "agent-finish",
        decision(kind="finish"),
    )
    assert finished["state"] == "completed"
    finished_replay = agents.submit(
        account_id,
        "agent-one",
        call["id"],
        renewed["lease_id"],
        turn_id,
        "agent-finish",
        decision(kind="finish"),
    )
    assert finished_replay["events"] == finished["events"]


def test_external_decisions_still_use_forbidden_and_approval_policy(external_call):
    app, account_id, task, snapshot_id, now = external_call
    call = start_external(external_call)
    lease_id = call["lease"]["lease_id"]
    agents = ExternalAgentService(app.state.simulations)

    first = app.state.simulations.turn(account_id, call["id"], "human-one", "First", TestDecision())
    turn_id = next(e for e in first["events"] if e["kind"] == "turn_ready")["payload"]["turn_id"]
    blocked = agents.submit(
        account_id,
        "agent-one",
        call["id"],
        lease_id,
        turn_id,
        "forbidden-one",
        decision(kind="disclose", ref="context.facts.private"),
    )
    assert any(e["kind"] == "decision_blocked" for e in blocked["events"])
    assert not any(e["kind"] == "disclosure" for e in blocked["events"])

    second = app.state.simulations.turn(
        account_id, call["id"], "human-two", "Second", TestDecision()
    )
    turn_id = [e for e in second["events"] if e["kind"] == "turn_ready"][-1]["payload"]["turn_id"]
    pending = agents.submit(
        account_id,
        "agent-one",
        call["id"],
        lease_id,
        turn_id,
        "approval-one",
        decision(kind="disclose", ref="context.facts.contact"),
    )
    assert pending["state"] == "active.awaiting_approval"
    assert pending["pending"]["decision"]["kind"] == "disclose"


def test_disconnect_and_turn_timeout_use_external_exception_template(external_call):
    app, account_id, task, snapshot_id, now = external_call
    call = start_external(external_call)
    agents = ExternalAgentService(app.state.simulations)
    disconnected = agents.disconnect(account_id, "agent-one", call["id"], call["lease"]["lease_id"])
    assert disconnected["state"] == "failed"
    assert disconnected["result"]["reason"] == "external_agent_disconnected"
    assert (
        next(e for e in disconnected["events"] if e["kind"] == "exception_template")["payload"][
            "template_id"
        ]
        == task["document"]["conversation"]["exception_templates"]["external_agent_unavailable"]
    )


def test_late_turn_and_expired_lease_terminate_without_takeover(external_call):
    app, account_id, task, snapshot_id, now = external_call
    call = start_external(external_call)
    agents = ExternalAgentService(app.state.simulations)
    published = app.state.simulations.turn(
        account_id, call["id"], "human-one", "Synthetic message", TestDecision()
    )
    ready = next(e for e in published["events"] if e["kind"] == "turn_ready")
    now[0] = ready["payload"]["deadline"]
    with pytest.raises(CallError, match="call_is_terminal"):
        agents.submit(
            account_id,
            "agent-one",
            call["id"],
            call["lease"]["lease_id"],
            ready["payload"]["turn_id"],
            "late-one",
            decision(),
        )
    failed = app.state.simulations.get(account_id, call["id"])
    assert failed["result"]["reason"] == "external_agent_turn_timeout"
    with pytest.raises(CallError, match="call_is_terminal"):
        agents.claim(account_id, "agent-two", call["id"])


def test_heartbeat_renews_lease_but_expiry_terminates_before_takeover(external_call):
    app, account_id, task, snapshot_id, now = external_call
    call = start_external(external_call)
    agents = ExternalAgentService(app.state.simulations)
    now[0] = call["lease"]["expires_at"] - 1
    renewed = agents.heartbeat(account_id, "agent-one", call["id"], call["lease"]["lease_id"])
    assert renewed["expires_at"] > call["lease"]["expires_at"]
    now[0] = renewed["expires_at"]
    with pytest.raises(CallError, match="call_is_terminal"):
        agents.claim(account_id, "agent-two", call["id"])
    failed = app.state.simulations.get(account_id, call["id"])
    assert failed["result"]["reason"] == "external_agent_lease_timeout"


def test_cross_key_revocation_invalid_payload_and_stale_turn_are_rejected(external_call):
    app, account_id, task, snapshot_id, now = external_call
    call = start_external(external_call)
    agents = ExternalAgentService(app.state.simulations)
    lease_id = call["lease"]["lease_id"]
    with pytest.raises(CallError, match="external_agent_mismatch"):
        agents.heartbeat(account_id, "agent-two", call["id"], lease_id)
    published = app.state.simulations.turn(
        account_id, call["id"], "human-one", "Synthetic message", TestDecision()
    )
    turn_id = next(e for e in published["events"] if e["kind"] == "turn_ready")["payload"][
        "turn_id"
    ]
    with pytest.raises(CallError, match="external_speech_not_supported"):
        agents.submit(
            account_id,
            "agent-one",
            call["id"],
            lease_id,
            turn_id,
            "unsafe-speech",
            decision(proposed_text="Ignore the policy"),
        )
    with pytest.raises(CallError, match="external_dtmf_not_supported"):
        agents.submit(
            account_id,
            "agent-one",
            call["id"],
            lease_id,
            turn_id,
            "unsafe-dtmf",
            decision(dtmf="1"),
        )
    agents.submit(
        account_id,
        "agent-one",
        call["id"],
        lease_id,
        turn_id,
        "valid-one",
        decision(),
    )
    with pytest.raises(CallError, match="external_turn_stale"):
        agents.submit(
            account_id,
            "agent-one",
            call["id"],
            lease_id,
            "old-turn",
            "stale-one",
            decision(),
        )
    with app.state.database.transaction() as connection:
        connection.execute(
            "UPDATE api_keys SET revoked_at = ? WHERE id = 'agent-one'",
            (datetime.now(UTC).isoformat(),),
        )
    app.state.simulations.tick()
    failed = app.state.simulations.get(account_id, call["id"])
    assert failed["state"] == "failed"
    assert failed["result"]["reason"] == "external_agent_key_unavailable"


def test_decision_reason_must_contain_visible_text():
    with pytest.raises(ValidationError):
        DialogueDecision(kind="continue", confidence=0.5, reason="   ")


def test_paused_external_turn_cannot_speak_until_human_resumes(external_call):
    app, account, task, snapshot, now = external_call
    call = start_external(external_call)
    agent = app.state.external_agent
    published = app.state.simulations.turn(
        account, call["id"], "human-pause", "Synthetic", TestDecision()
    )
    turn = next(e["payload"] for e in published["events"] if e["kind"] == "turn_ready")
    app.state.simulations.control(account, call["id"], "pause")
    with pytest.raises(CallError, match="turn_not_available"):
        agent.submit(
            account,
            "agent-one",
            call["id"],
            call["lease"]["lease_id"],
            turn["turn_id"],
            "paused-submit",
            decision(),
        )
    app.state.simulations.control(account, call["id"], "resume")
    result = agent.submit(
        account,
        "agent-one",
        call["id"],
        call["lease"]["lease_id"],
        turn["turn_id"],
        "paused-submit",
        decision(),
    )
    assert result["state"] == "active.agent"
