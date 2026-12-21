from __future__ import annotations

from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from aidovox.app import create_app
from aidovox.config import Settings

CREDENTIALS = {"username": "synthetic-admin", "password": "synthetic-admin-password"}


@pytest.fixture
def attempts(tmp_path):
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
        app.state.scheduler.clock = lambda: datetime(2026, 1, 5, 10, 0, tzinfo=UTC)
        yield app, client, login["account"]["id"]


def test_due_tasks_and_attempt_lifecycle(attempts):
    _, client, _ = attempts
    task = client.post("/api/simulation-demo").json()
    assert client.post(f"/api/tasks/{task['id']}/preflight").status_code == 201
    due = client.get("/api/attempts/due").json()
    assert any(item["task_id"] == task["id"] for item in due)
    attempt = client.post("/api/attempts", json={"task_id": task["id"]}).json()
    assert attempt["state"] == "due"
    assert [item["id"] for item in client.get("/api/attempts").json()] == [attempt["id"]]
    cancelled = client.post(f"/api/attempts/{attempt['id']}/cancel").json()
    assert cancelled["state"] == "cancelled"


def test_dispatch_due_starts_builtin_llm(attempts):
    _, client, _ = attempts
    task = client.post("/api/simulation-demo").json()
    preflight = client.post(f"/api/tasks/{task['id']}/preflight").json()
    snapshot_id = preflight["snapshot"]["id"]
    assert client.post(f"/api/preflights/{snapshot_id}/confirm").status_code == 200
    dispatched = client.post("/api/attempts/dispatch").json()
    assert len(dispatched) == 1
    attempt = dispatched[0]
    assert attempt["state"] == "dispatching" and attempt["call_id"]
    calls = client.get("/api/simulations").json()
    assert any(call["id"] == attempt["call_id"] for call in calls)


def test_dispatch_all_iterates_accounts(attempts):
    app, client, _ = attempts
    task = client.post("/api/simulation-demo").json()
    preflight = client.post(f"/api/tasks/{task['id']}/preflight").json()
    assert client.post(f"/api/preflights/{preflight['snapshot']['id']}/confirm").status_code == 200
    results = app.state.scheduler.dispatch_all()
    assert any(item.state == "dispatching" for item in results)


def test_dispatch_due_requires_confirmation(attempts):
    _, client, _ = attempts
    task = client.post("/api/simulation-demo").json()
    assert client.post(f"/api/tasks/{task['id']}/preflight").status_code == 201
    dispatched = client.post("/api/attempts/dispatch").json()
    assert len(dispatched) == 1
    assert dispatched[0]["state"] == "due"
    assert dispatched[0]["reason"] == "confirmation_required"
    assert client.get("/api/simulations").json() == []


def test_dispatch_due_blocked_while_call_active(attempts):
    _, client, _ = attempts
    task = client.post("/api/simulation-demo").json()
    preflight = client.post(f"/api/tasks/{task['id']}/preflight").json()
    snapshot_id = preflight["snapshot"]["id"]
    assert client.post(f"/api/preflights/{snapshot_id}/confirm").status_code == 200
    assert (
        client.post(
            "/api/simulations",
            json={
                "snapshot_id": snapshot_id,
                "idempotency_key": "attempt-dispatch-busy",
                "test_driver_confirmed": True,
            },
        ).status_code
        == 201
    )
    dispatched = client.post("/api/attempts/dispatch").json()
    assert len(dispatched) == 1 and dispatched[0]["state"] == "blocked_busy"


def test_retry_advice_follows_the_outcome_and_the_attempt_budget(attempts):
    app, client, account = attempts
    scheduler = app.state.scheduler
    task = client.post("/api/simulation-demo").json()
    retry = app.state.tasks.get(account, task["id"]).revision.document.conversation.retry
    assert retry.enabled and "closed" in retry.retry_on and retry.max_additional_attempts == 1
    assert scheduler.retry_advice(account, task["id"]) is None  # no call yet

    def call(reason: str, call_id: str) -> None:
        attempt = scheduler.begin_attempt(account, task["id"])
        scheduler.finish_attempt(
            account, attempt.id, state="finished", call_id=call_id, reason=reason
        )

    call("resolved", "call-1")
    assert scheduler.retry_advice(account, task["id"]) is None
    call("outbound_failed", "call-2")
    # Two calls already used the one allowed repeat.
    assert scheduler.retry_advice(account, task["id"]) is None

    fresh = client.post("/api/simulation-demo").json()
    attempt = scheduler.begin_attempt(account, fresh["id"])
    scheduler.finish_attempt(
        account, attempt.id, state="failed", call_id="call-3", reason="outbound_failed"
    )
    assert scheduler.retry_advice(account, fresh["id"])["reason"] == "no_connection"


def test_retry_advice_suggests_a_time_inside_the_schedule(attempts):
    app, client, account = attempts
    scheduler = app.state.scheduler
    task = client.post("/api/simulation-demo").json()
    attempt = scheduler.begin_attempt(account, task["id"])
    scheduler.finish_attempt(
        account, attempt.id, state="finished", call_id="call-1", reason="closed"
    )
    advice = scheduler.retry_advice(account, task["id"])
    assert advice["reason"] == "closed" and advice["call_id"] == "call-1"
    assert advice["left"] == 1 and advice["task_id"] == task["id"]
    assert datetime.fromisoformat(advice["after"]) >= datetime(2026, 1, 5, 10, 5, tzinfo=UTC)
    failed = scheduler.begin_attempt(account, task["id"])
    scheduler.finish_attempt(
        account, failed.id, state="failed", call_id="call-2", reason="outbound_failed"
    )
    assert scheduler.retry_advice(account, task["id"]) is None  # budget spent
