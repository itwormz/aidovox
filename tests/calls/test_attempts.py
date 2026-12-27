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


@pytest.mark.parametrize("state", ["dialing", "dispatching", "finished", "failed"])
def test_cancelling_keeps_an_attempt_that_no_longer_waits(attempts, state):
    app, client, account = attempts
    task = client.post("/api/simulation-demo").json()
    attempt = client.post("/api/attempts", json={"task_id": task["id"]}).json()
    before = app.state.scheduler.finish_attempt(
        account, attempt["id"], state=state, call_id="synthetic-call", reason="closed"
    )
    response = client.post(f"/api/attempts/{attempt['id']}/cancel")
    assert response.status_code == 409
    assert response.json() == {"detail": {"code": "attempt_not_waiting"}}
    assert app.state.scheduler.get_attempt(account, attempt["id"]) == before


@pytest.mark.parametrize("state", ["blocked_busy", "awaiting_external_agent"])
def test_a_waiting_attempt_is_cancelled_and_a_repeat_changes_nothing(attempts, state):
    app, client, account = attempts
    task = client.post("/api/simulation-demo").json()
    attempt = client.post("/api/attempts", json={"task_id": task["id"]}).json()
    app.state.scheduler.finish_attempt(account, attempt["id"], state=state)
    path = f"/api/attempts/{attempt['id']}/cancel"
    first = client.post(path).json()
    assert first["state"] == "cancelled"
    app.state.scheduler.clock = lambda: datetime(2026, 1, 5, 11, 0, tzinfo=UTC)
    assert client.post(path).json() == first


def test_a_cancelled_call_keeps_its_id(attempts):
    app, client, account = attempts
    task = client.post("/api/simulation-demo").json()
    attempt = client.post("/api/attempts", json={"task_id": task["id"]}).json()
    before = app.state.scheduler.finish_attempt(
        account,
        attempt["id"],
        state="cancelled",
        call_id="synthetic-call",
        reason="outbound_cancelled",
    )
    assert client.post(f"/api/attempts/{attempt['id']}/cancel").json() == before.model_dump()


def test_cancelling_an_unknown_attempt_is_not_found(attempts):
    _, client, _ = attempts
    response = client.post("/api/attempts/synthetic-unknown/cancel")
    assert response.status_code == 404
    assert response.json() == {"detail": {"code": "attempt_not_found"}}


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


def test_an_attempt_that_never_called_leaves_the_repeat_limit_alone(attempts):
    app, client, account = attempts
    task = client.post("/api/simulation-demo").json()
    attempt = client.post("/api/attempts", json={"task_id": task["id"]}).json()
    app.state.scheduler.finish_attempt(account, attempt["id"], state="failed", reason="placeholder")
    preflight = client.post(f"/api/tasks/{task['id']}/preflight").json()
    assert client.post(f"/api/preflights/{preflight['snapshot']['id']}/confirm").status_code == 200
    assert client.post("/api/attempts/dispatch").json()[0]["state"] == "dispatching"


def test_a_crash_while_dialing_does_not_leave_the_attempt_dialing(attempts):
    app, client, account = attempts
    task = client.post("/api/simulation-demo").json()
    attempt = client.post("/api/attempts", json={"task_id": task["id"]}).json()
    app.state.scheduler.finish_attempt(
        account, attempt["id"], state="dialing", call_id="synthetic-call"
    )
    with TestClient(create_app(app.state.settings)) as _restarted:
        pass
    after = app.state.scheduler.get_attempt(account, attempt["id"])
    assert (after.state, after.call_id, after.reason) == (
        "failed",
        "synthetic-call",
        "server_restart",
    )
    assert app.state.scheduler.retry_advice(account, task["id"]) is None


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


def test_retry_is_offered_after_a_service_failure_when_the_scenario_asks_for_it(attempts):
    app, client, account = attempts
    scheduler = app.state.scheduler
    task = client.post("/api/simulation-demo").json()
    attempt = scheduler.begin_attempt(account, task["id"])
    scheduler.finish_attempt(
        account, attempt.id, state="finished", call_id="call-1", reason="service_failure"
    )
    assert scheduler.retry_advice(account, task["id"]) is None
    saved = client.get(f"/api/tasks/{task['id']}").json()
    saved["document"]["conversation"]["retry"]["retry_on"] = ["service_failure"]
    body = {"document": saved["document"], "expected_revision": saved["revision"]}
    assert client.put(f"/api/tasks/{task['id']}", json=body).status_code == 200
    assert scheduler.retry_advice(account, task["id"])["reason"] == "service_failure"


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
    # Reading the same advice later does not move the suggested time.
    scheduler.clock = lambda: datetime(2026, 1, 5, 10, 30, tzinfo=UTC)
    assert scheduler.retry_advice(account, task["id"])["after"] == advice["after"]
    failed = scheduler.begin_attempt(account, task["id"])
    scheduler.finish_attempt(
        account, failed.id, state="failed", call_id="call-2", reason="outbound_failed"
    )
    assert scheduler.retry_advice(account, task["id"]) is None  # budget spent


def test_retry_advice_rechecks_expiry_after_moving_into_the_window(attempts):
    app, client, account = attempts
    scheduler = app.state.scheduler
    task = client.post("/api/simulation-demo").json()
    record = app.state.tasks.get(account, task["id"])
    document = record.revision.document
    window = document.schedule.allowed_window.model_copy(
        update={
            "days": ["mon", "tue", "wed", "thu", "fri"],
            "start_local": "09:00",
            "end_local": "17:00",
        }
    )
    schedule = document.schedule.model_copy(
        update={
            "timezone": "UTC",
            "allowed_window": window,
            "not_before": None,
            "expires_at": "2026-01-05T18:00:00+00:00",
        }
    )
    retry = document.conversation.retry.model_copy(
        update={"interval_seconds": 300, "respect_schedule_window": True}
    )
    conversation = document.conversation.model_copy(update={"retry": retry})
    document = document.model_copy(update={"schedule": schedule, "conversation": conversation})
    app.state.tasks.save_revision(
        account, task["id"], document, expected_revision=record.current_revision
    )
    # Monday 16:59 + five minutes lands after the window; the next window (Tuesday 09:00)
    # comes after the task expires, so no repeat is offered.
    scheduler.clock = lambda: datetime(2026, 1, 5, 16, 59, tzinfo=UTC)
    attempt = scheduler.begin_attempt(account, task["id"])
    scheduler.finish_attempt(
        account, attempt.id, state="finished", call_id="call-1", reason="closed"
    )
    assert scheduler.retry_advice(account, task["id"]) is None
