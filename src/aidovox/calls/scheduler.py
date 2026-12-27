from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import UTC, datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from ..storage.database import Database
from ..tasks.schema import Schedule, StrictModel, TaskDocument
from ..tasks.store import TaskStore
from .service import CallError, SimulationService

WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
TERMINAL_CALL_STATES = {"completed", "failed", "cancelled"}
# Outcomes a scenario may retry on (conversation.retry.retry_on); older names map to new ones.
RETRY_OUTCOMES = {
    "no_connection",  # the dial failed: busy, no answer or a network error
    "dropped",  # the line dropped during a hold or transfer
    "closed",
    "callback_promised",
    "hung_up",
    "silent",
    "hold_limit",
    "ivr_failed",
    "voicemail",
    "service_failure",  # recognition, the model or the voice kept failing
}
RETRY_ALIASES = {"disconnected_during_hold": "dropped"}


def _timestamp() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class ScheduleDecision(StrictModel):
    state: Literal["not_before", "due", "expired", "outside_window"]
    next_allowed: str | None = None
    when_missed: str | None = None


class AttemptView(StrictModel):
    id: str
    task_id: str
    revision_id: str
    state: str
    scheduled_for: str | None = None
    reason: str | None = None
    call_id: str | None = None
    created_at: str
    updated_at: str


def _aware(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _in_window(local: datetime, window) -> bool:
    if WEEKDAYS[local.weekday()] not in window.days:
        return False
    start = time.fromisoformat(window.start_local)
    end = time.fromisoformat(window.end_local)
    return start <= local.time() <= end


def _next_allowed(now: datetime, schedule: Schedule) -> datetime | None:
    zone = ZoneInfo(schedule.timezone)
    local = now.astimezone(zone)
    window = schedule.allowed_window
    start = time.fromisoformat(window.start_local)
    end = time.fromisoformat(window.end_local)
    for offset in range(0, 8):
        day = (local + timedelta(days=offset)).date()
        if WEEKDAYS[day.weekday()] not in window.days:
            continue
        if offset == 0 and local.time() > end:
            continue
        candidate = datetime.combine(day, start, tzinfo=zone)
        if candidate > local:
            return candidate
    return None


def evaluate_schedule(schedule: Schedule, now: datetime) -> ScheduleDecision:
    """Decide whether a scheduled attempt is due, early, expired or outside its window."""
    if now.tzinfo is None:
        now = now.replace(tzinfo=UTC)
    if now >= _aware(schedule.expires_at):
        return ScheduleDecision(state="expired")
    if schedule.not_before and now < _aware(schedule.not_before):
        return ScheduleDecision(
            state="not_before", next_allowed=_aware(schedule.not_before).isoformat()
        )
    local = now.astimezone(ZoneInfo(schedule.timezone))
    if _in_window(local, schedule.allowed_window):
        return ScheduleDecision(state="due")
    following = _next_allowed(now, schedule)
    return ScheduleDecision(
        state="outside_window",
        next_allowed=following.isoformat() if following else None,
        when_missed=schedule.when_missed,
    )


class SchedulerService:
    """Persisted call attempts: due evaluation, blocked_busy and per-attempt lifecycle."""

    def __init__(
        self,
        database: Database,
        tasks: TaskStore,
        simulations: SimulationService,
        clock: Callable[[], datetime] | None = None,
    ):
        self.db = database
        self.tasks = tasks
        self.simulations = simulations
        self.clock = clock or (lambda: datetime.now(UTC))

    def due_tasks(self, account_id: str) -> list[dict[str, str | None]]:
        now = self.clock()
        rows = self.db.connection.execute(
            "SELECT t.id, r.id AS revision_id, r.document FROM call_tasks t "
            "JOIN task_revisions r ON r.task_id = t.id AND r.revision = t.current_revision "
            "WHERE t.account_id = ? AND t.status = 'ready'",
            (account_id,),
        ).fetchall()
        due: list[dict[str, str | None]] = []
        for row in rows:
            document = TaskDocument.model_validate_json(row["document"])
            decision = evaluate_schedule(document.schedule, now)
            if decision.state == "due":
                due.append(
                    {
                        "task_id": row["id"],
                        "revision_id": row["revision_id"],
                        "next_allowed": decision.next_allowed,
                    }
                )
        return due

    def dispatch_all(self) -> list[AttemptView]:
        """Dispatch due attempts for every account (watchdog autorun)."""
        results: list[AttemptView] = []
        for row in self.db.connection.execute("SELECT id FROM accounts"):
            results.extend(self.dispatch_due(row["id"]))
        return results

    def dispatch_due(self, account_id: str) -> list[AttemptView]:
        """Start due attempts. `builtin_llm` runs preapproved retries; external waits.

        Real PSTN dial is wired by M7/M8; this dispatches the existing text dry-run.
        """
        results: list[AttemptView] = []
        for item in self.due_tasks(account_id):
            attempt = self.begin_attempt(account_id, item["task_id"])
            if attempt.state == "due":
                attempt = self._auto_start(account_id, attempt)
            results.append(attempt)
        return results

    def _auto_start(self, account_id: str, attempt: AttemptView) -> AttemptView:
        task = self.tasks.get(account_id, attempt.task_id)
        retry = task.revision.document.conversation.retry
        prior = self.db.connection.execute(
            "SELECT COUNT(*) FROM call_attempts WHERE account_id = ? AND task_id = ? "
            "AND state IN ('finished', 'failed') AND call_id IS NOT NULL",
            (account_id, attempt.task_id),
        ).fetchone()[0]
        if prior > 0 and (
            not retry.enabled
            or retry.authorization != "preapproved_in_task"
            or prior >= retry.max_additional_attempts
        ):
            return attempt
        snapshot = self.tasks.fresh_confirmed_preflight(account_id, attempt.task_id)
        if snapshot is None:
            return self.finish_attempt(
                account_id, attempt.id, state="due", reason="confirmation_required"
            )
        try:
            call = self.simulations.start(account_id, snapshot.id, f"attempt-{attempt.id}")
        except CallError:
            return self.finish_attempt(
                account_id, attempt.id, state="blocked_busy", reason="instance_busy"
            )
        return self.finish_attempt(account_id, attempt.id, state="dispatching", call_id=call["id"])

    def retry_advice(self, account_id: str, task_id: str) -> dict | None:
        """Whether the task's last real call may be repeated, why and from when.

        A repeat still needs a new review and the user's confirmation; this only advises.
        """
        rows = self.db.connection.execute(
            "SELECT reason, call_id, updated_at FROM call_attempts "
            "WHERE account_id = ? AND task_id = ? "
            "AND state IN ('finished', 'failed') AND call_id IS NOT NULL ORDER BY created_at",
            (account_id, task_id),
        ).fetchall()
        if not rows:
            return None
        last = rows[-1]
        reason = last["reason"] or ""
        outcome = "no_connection" if reason == "outbound_failed" else reason
        document = self.tasks.get(account_id, task_id).revision.document
        retry = document.conversation.retry
        wanted = {RETRY_ALIASES.get(code, code) for code in retry.retry_on}
        left = retry.max_additional_attempts - (len(rows) - 1)
        if not retry.enabled or outcome not in RETRY_OUTCOMES & wanted or left <= 0:
            return None
        # Count the interval from when the last attempt ended, so the advice stays put.
        after = _aware(last["updated_at"]) + timedelta(seconds=retry.interval_seconds)
        for _ in range(4):
            decision = evaluate_schedule(document.schedule, after)
            if decision.state == "expired":
                return None
            moved = decision.state == "not_before" or (
                decision.state == "outside_window" and retry.respect_schedule_window
            )
            if not moved:
                break
            if decision.next_allowed is None:
                return None
            after = _aware(decision.next_allowed)
        else:
            return None
        return {
            "task_id": task_id,
            "call_id": last["call_id"],
            "reason": outcome,
            "after": after.isoformat(timespec="seconds"),
            "left": left,
        }

    def begin_attempt(self, account_id: str, task_id: str) -> AttemptView:
        now = self.clock()
        task = self.tasks.get(account_id, task_id)
        issues = self.tasks.validation_issues(account_id, task_id, for_execution=True)
        if issues:
            return self._insert(account_id, task, "failed", now, reason=issues[0].code)
        busy = any(
            call["state"] not in TERMINAL_CALL_STATES for call in self.simulations.list(account_id)
        )
        driver = task.revision.document.runtime.dialogue_driver
        if busy:
            state, reason = "blocked_busy", "instance_busy"
        elif driver == "external_agent":
            state, reason = "awaiting_external_agent", None
        else:
            state, reason = "due", None
        return self._insert(account_id, task, state, now, reason=reason)

    def finish_attempt(
        self,
        account_id: str,
        attempt_id: str,
        *,
        state: str = "finished",
        call_id: str | None = None,
        reason: str | None = None,
    ) -> AttemptView:
        now = self.clock().astimezone(UTC).isoformat(timespec="seconds")
        with self.db.transaction() as connection:
            connection.execute(
                "UPDATE call_attempts SET state = ?, call_id = ?, reason = ?, updated_at = ? "
                "WHERE account_id = ? AND id = ?",
                (state, call_id, reason, now, account_id, attempt_id),
            )
        return self.get_attempt(account_id, attempt_id)

    def close_interrupted(self) -> None:
        """At startup no phone call is running: fail attempts a crash left dialing."""
        now = self.clock().astimezone(UTC).isoformat(timespec="seconds")
        with self.db.transaction() as connection:
            connection.execute(
                "UPDATE call_attempts SET state = 'failed', reason = 'server_restart', "
                "updated_at = ? WHERE state = 'dialing'",
                (now,),
            )

    def cancel_attempt(self, account_id: str, attempt_id: str) -> AttemptView:
        """Cancel an attempt that still waits; one with a call or an outcome keeps its record."""
        now = self.clock().astimezone(UTC).isoformat(timespec="seconds")
        with self.db.transaction() as connection:
            connection.execute(
                "UPDATE call_attempts SET state = 'cancelled', reason = 'cancelled', "
                "updated_at = ? WHERE account_id = ? AND id = ? "
                "AND state IN ('due', 'blocked_busy', 'awaiting_external_agent')",
                (now, account_id, attempt_id),
            )
        attempt = self.get_attempt(account_id, attempt_id)
        if attempt.state != "cancelled":
            raise CallError("attempt_not_waiting")
        return attempt

    def list_attempts(self, account_id: str) -> list[AttemptView]:
        rows = self.db.connection.execute(
            "SELECT * FROM call_attempts WHERE account_id = ? ORDER BY created_at",
            (account_id,),
        ).fetchall()
        return [self._view(row) for row in rows]

    def get_attempt(self, account_id: str, attempt_id: str) -> AttemptView:
        row = self.db.connection.execute(
            "SELECT * FROM call_attempts WHERE account_id = ? AND id = ?",
            (account_id, attempt_id),
        ).fetchone()
        if row is None:
            raise CallError("attempt_not_found", 404)
        return self._view(row)

    def _insert(
        self, account_id: str, task, state: str, now: datetime, reason: str | None
    ) -> AttemptView:
        attempt_id = uuid.uuid4().hex
        stamp = _timestamp()
        with self.db.transaction() as connection:
            connection.execute(
                "INSERT INTO call_attempts"
                "(id, account_id, task_id, revision_id, state, scheduled_for, reason, call_id, "
                "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, NULL, ?, ?)",
                (
                    attempt_id,
                    account_id,
                    task.id,
                    task.revision.id,
                    state,
                    now.isoformat(),
                    reason,
                    stamp,
                    stamp,
                ),
            )
        return self.get_attempt(account_id, attempt_id)

    @staticmethod
    def _view(row) -> AttemptView:
        return AttemptView(
            id=row["id"],
            task_id=row["task_id"],
            revision_id=row["revision_id"],
            state=row["state"],
            scheduled_for=row["scheduled_for"],
            reason=row["reason"],
            call_id=row["call_id"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )
