from __future__ import annotations

import hashlib
import json
import sqlite3
import time
import uuid
from collections.abc import Callable
from datetime import datetime
from decimal import Decimal, InvalidOperation

from aidovox.storage.database import Database
from aidovox.tasks.cases import with_case
from aidovox.tasks.policy import PolicySnapshot
from aidovox.tasks.schema import TaskDocument
from aidovox.tasks.store import TaskStore

from .dialogue import price_choice
from .evidence import EvidenceClaim, EvidenceLog
from .fakes import FakeDialogue, FakeSTT, FakeTelephony, FakeTTS, TestDecision

TERMINAL = frozenset({"completed", "failed", "cancelled"})
TRANSITIONS = {
    "ready": {"dialing"},
    "dialing": {"ringing"},
    "ringing": {"active.agent"},
    "active.agent": {"active.awaiting_approval", "active.paused", "completing"},
    "active.awaiting_approval": {"active.agent", "completing"},
    "active.paused": {"active.agent", "completing"},
    "completing": TERMINAL,
}


class CallError(ValueError):
    def __init__(self, code: str, status: int = 409):
        super().__init__(code)
        self.code = code
        self.status = status


def encoded(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


class SimulationService:
    """Synchronous transactions: no awaits, network or model inference under the DB lock."""

    def __init__(
        self, database: Database, tasks: TaskStore, clock: Callable[[], float] = time.time
    ):
        self.db, self.tasks, self.clock = database, tasks, clock
        self.evidence = EvidenceLog(database)
        self.stt, self.dialogue = FakeSTT(), FakeDialogue()
        self.tts, self.telephony = FakeTTS(), FakeTelephony()

    def start(
        self,
        account_id: str,
        snapshot_id: str,
        idempotency_key: str,
        *,
        agent_key_id: str | None = None,
    ) -> dict:
        self.tick()
        with self.db.transaction():
            existing = self.db.connection.execute(
                "SELECT * FROM simulation_calls WHERE account_id = ? AND idempotency_key = ?",
                (account_id, idempotency_key),
            ).fetchone()
            if existing:
                if existing["snapshot_id"] != snapshot_id:
                    raise CallError("idempotency_conflict")
                if existing["external_agent_key_id"]:
                    self._require_agent_key(account_id, agent_key_id)
                    if existing["external_agent_key_id"] != agent_key_id:
                        raise CallError("external_agent_mismatch", 403)
                return self._with_lease(self.get(account_id, existing["id"]), existing)
            snapshot = self.tasks.get_fresh_preflight(account_id, snapshot_id)
            preflight = self.db.connection.execute(
                "SELECT task_id, confirmed_at FROM preflight_snapshots WHERE id = ?",
                (snapshot_id,),
            ).fetchone()
            if not preflight["confirmed_at"]:
                raise CallError("preflight_confirmation_required")
            task = self.tasks.get(account_id, preflight["task_id"]).revision.document
            if task.runtime.dialogue_driver == "none":
                raise CallError("dialogue_engine_missing")
            external = task.runtime.dialogue_driver == "external_agent"
            if external:
                if not agent_key_id:
                    raise CallError("external_agent_required")
                self._require_agent_key(account_id, agent_key_id)
            # Only the explicit test driver is wired here. This never claims model readiness.
            safe_policy = snapshot.model_dump(mode="json")
            safe_policy["context_values"] = {}
            call_id, now = str(uuid.uuid4()), self.clock()
            lease_id = str(uuid.uuid4()) if external else None
            lease_expires = (
                now + task.runtime.external_agent.lease_timeout_seconds if external else None
            )
            try:
                self.db.connection.execute(
                    """INSERT INTO simulation_calls
                    (id, account_id, task_id, snapshot_id, idempotency_key, state,
                     policy, task_document, started_at, deadline, external_agent_key_id,
                     external_lease_id, external_lease_expires_at)
                    VALUES (?, ?, ?, ?, ?, 'ready', ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        call_id,
                        account_id,
                        preflight["task_id"],
                        snapshot_id,
                        idempotency_key,
                        encoded(safe_policy),
                        task.model_dump_json(),
                        now,
                        now + task.safety.max_call_duration_seconds,
                        agent_key_id if external else None,
                        lease_id,
                        lease_expires,
                    ),
                )
            except sqlite3.IntegrityError as error:
                raise CallError("instance_busy") from error
            self._event(call_id, "simulation_started", self.telephony.connect())
            for state in ("dialing", "ringing", "active.agent"):
                self._transition(call_id, state)
            self._event(call_id, "caller", self.tts.render("simulation_opening"))
        result = self.get(account_id, call_id)
        return self._with_lease(result, self._owned(account_id, call_id))

    def get(self, account_id: str, call_id: str, *, after: int = 0) -> dict:
        row = self._owned(account_id, call_id)
        events = self.db.connection.execute(
            "SELECT * FROM simulation_events WHERE call_id = ? AND sequence > ? ORDER BY sequence",
            (call_id, after),
        ).fetchall()
        policy = PolicySnapshot.model_validate_json(row["policy"])
        return {
            "id": call_id,
            "task_id": row["task_id"],
            "snapshot_id": row["snapshot_id"],
            "state": row["state"],
            "mode": "synthetic_text",
            "driver": "external_agent"
            if TaskDocument.model_validate_json(row["task_document"]).runtime.dialogue_driver
            == "external_agent"
            else "fake",
            "cost": "0",
            "awaiting_external_turn": bool(row["external_turn"]),
            "started_at": row["started_at"],
            "deadline": row["deadline"],
            "pending": json.loads(row["pending"]) if row["pending"] else None,
            "result": json.loads(row["result"]) if row["result"] else None,
            "events": [
                dict(
                    id=e["id"],
                    sequence=e["sequence"],
                    kind=e["kind"],
                    payload=json.loads(e["payload"]),
                    created_at=e["created_at"],
                )
                for e in events
            ],
            "fields": [f.model_dump() for f in policy.disclosures],
            "actions": [a.model_dump() for a in policy.actions],
            "verification": self.evidence.projection(call_id, self._verification_refs(row)),
        }

    def _verification_refs(self, row: sqlite3.Row) -> list[str]:
        task = TaskDocument.model_validate_json(row["task_document"])
        refs = [field.ref for field in task.verification.fields]
        if task.written_followup.mode != "disabled":
            refs.extend(channel.recipient_ref for channel in task.written_followup.channels)
        return list(dict.fromkeys(refs))

    def annotate(self, account_id: str, call_id: str, claim: EvidenceClaim) -> dict:
        self.tick()
        with self.db.transaction():
            row = self._owned(account_id, call_id)
            if not self._command(call_id, claim.request_id, {"verification": claim.model_dump()}):
                return self.get(account_id, call_id)
            if row["state"] not in {"active.agent", "active.paused"}:
                raise CallError("verification_not_available")
            if claim.ref not in self._verification_refs(row):
                raise CallError("verification_field_not_declared")
            self._event(call_id, "verification_updated", self.evidence.apply(call_id, claim))
        return self.get(account_id, call_id)

    def list(self, account_id: str) -> list[dict]:
        rows = self.db.connection.execute(
            "SELECT id, task_id, snapshot_id, state, started_at, "
            "json_extract(task_document, '$.metadata.title') AS title, "
            "json_extract(task_document, '$.target.organization') AS recipient, "
            "json_extract(task_document, '$.metadata.tags') AS tags FROM simulation_calls "
            "WHERE account_id = ? ORDER BY started_at DESC LIMIT 100",
            (account_id,),
        ).fetchall()
        return [with_case(dict(row)) for row in rows]

    def turn(
        self, account_id: str, call_id: str, request_id: str, text: str, decision: TestDecision
    ) -> dict:
        self.tick()
        with self.db.transaction():
            row = self._owned(account_id, call_id)
            if not self._command(
                call_id, request_id, {"text": text, "decision": decision.model_dump()}
            ):
                return self.get(account_id, call_id)
            if row["state"] != "active.agent":
                raise CallError("turn_not_available")
            untrusted = self.stt.transcribe(text)
            self._event(call_id, "target", untrusted)
            task = TaskDocument.model_validate_json(row["task_document"])
            if task.runtime.dialogue_driver == "external_agent":
                if decision != TestDecision():
                    raise CallError("external_decision_required", 422)
                if row["external_turn"]:
                    raise CallError("turn_not_available")
                turn = {
                    "turn_id": str(uuid.uuid4()),
                    "transcript": untrusted,
                    "deadline": self.clock() + task.runtime.external_agent.turn_timeout_seconds,
                }
                self.db.connection.execute(
                    "UPDATE simulation_calls SET external_turn = ?, external_turn_deadline = ? "
                    "WHERE id = ?",
                    (encoded(turn), turn["deadline"], call_id),
                )
                self._event(call_id, "turn_ready", turn)
                return self.get(account_id, call_id)
            selected = self.dialogue.decide(untrusted, decision)
            self._decide(row, selected)
        return self.get(account_id, call_id)

    def control(self, account_id: str, call_id: str, operation: str, text: str = "") -> dict:
        self.tick()
        with self.db.transaction():
            row = self._owned(account_id, call_id)
            if row["state"] in TERMINAL:
                if operation == "stop":
                    return self.get(account_id, call_id)
                raise CallError("call_is_terminal")
            if operation == "stop":
                self._finish(row, "cancelled", "emergency_stop")
            elif operation == "pause":
                if row["state"] == "active.agent":
                    self._event(call_id, "playback_stopped", self.telephony.stop_audio())
                    self._transition(call_id, "active.paused")
                elif row["state"] != "active.paused":
                    raise CallError("approval_pending")
            elif operation == "resume":
                if row["state"] == "active.paused":
                    self._transition(call_id, "active.agent")
                elif row["state"] != "active.agent":
                    raise CallError("approval_pending")
            elif operation == "coach":
                task = TaskDocument.model_validate_json(row["task_document"])
                if not task.human_control.allow_text_coaching:
                    raise CallError("coaching_disabled", 403)
                self._event(
                    call_id,
                    "coaching",
                    {"text": text, "policy_changed": False, "driver_applied": False},
                )
            else:
                raise CallError("unknown_control", 422)
        return self.get(account_id, call_id)

    def approve(self, account_id: str, call_id: str, approval_id: str, approved: bool) -> dict:
        self.tick()
        with self.db.transaction():
            row = self._owned(account_id, call_id)
            pending = json.loads(row["pending"]) if row["pending"] else None
            if row["state"] != "active.awaiting_approval" or not pending:
                raise CallError("approval_not_pending")
            if pending["id"] != approval_id:
                raise CallError("approval_mismatch")
            self._event(call_id, "approval_resolved", {"id": approval_id, "approved": approved})
            self.db.connection.execute(
                "UPDATE simulation_calls SET pending = NULL WHERE id = ?", (call_id,)
            )
            self._transition(call_id, "active.agent")
            if approved:
                self._decide(row, TestDecision.model_validate(pending["decision"]), approved=True)
            elif pending["decision"]["kind"] == "off_topic":
                self._finish(row, "failed", "off_topic_declined")
            else:
                self._event(call_id, "caller", self.tts.render("polite_refusal"))
        return self.get(account_id, call_id)

    def tick(self) -> None:
        with self.db.transaction():
            rows = self.db.connection.execute(
                "SELECT * FROM simulation_calls "
                "WHERE state NOT IN ('completed','failed','cancelled')"
            ).fetchall()
            for row in rows:
                pending = json.loads(row["pending"]) if row["pending"] else None
                if self.clock() >= row["deadline"]:
                    self._finish(row, "failed", "duration_limit")
                elif pending and self.clock() >= pending["expires_at"]:
                    self._finish(row, "failed", "approval_timeout")
                elif row["external_agent_key_id"] and not self._agent_key_available(
                    row["account_id"], row["external_agent_key_id"]
                ):
                    self._finish(row, "failed", "external_agent_key_unavailable")
                elif (
                    row["external_turn_deadline"] is not None
                    and self.clock() >= row["external_turn_deadline"]
                ):
                    self._finish(row, "failed", "external_agent_turn_timeout")
                elif (
                    row["external_lease_expires_at"] is not None
                    and self.clock() >= row["external_lease_expires_at"]
                ):
                    self._finish(row, "failed", "external_agent_lease_timeout")
                elif not self.db.connection.execute(
                    "SELECT 1 FROM accounts WHERE id = ? AND status = 'active'",
                    (row["account_id"],),
                ).fetchone():
                    self._finish(row, "failed", "account_disabled")

    def abort_active(self, reason: str) -> None:
        with self.db.transaction():
            rows = self.db.connection.execute(
                "SELECT * FROM simulation_calls "
                "WHERE state NOT IN ('completed','failed','cancelled')"
            ).fetchall()
            for row in rows:
                self._finish(row, "failed", reason)

    def _decide(self, row: sqlite3.Row, decision: TestDecision, *, approved: bool = False) -> None:
        call_id = row["id"]
        policy = PolicySnapshot.model_validate_json(row["policy"])
        mode, reason = "allowed", None
        verification_text = None
        if decision.kind == "off_topic":
            task = TaskDocument.model_validate_json(row["task_document"])
            redirects = self.db.connection.execute(
                "SELECT count(*) FROM simulation_events "
                "WHERE call_id = ? AND kind = 'off_topic_redirect'",
                (call_id,),
            ).fetchone()[0]
            if approved:
                self._event(call_id, "caller", self.tts.render("continue_toward_goal"))
                return
            if redirects < task.conversation.off_topic.redirect_attempts:
                self._event(call_id, "off_topic_redirect", {"attempt": redirects + 1})
                self._event(call_id, "caller", self.tts.render("return_to_goal"))
                return
            if task.conversation.off_topic.after_limit == "request_human":
                mode = "requires_approval"
            else:
                # The deterministic test driver chooses the permitted end-call branch.
                self._finish(row, "failed", "off_topic_limit")
                return
        if decision.kind in {"repeat_value", "confirm_value"}:
            if decision.ref not in self._verification_refs(row):
                raise CallError("verification_field_not_declared")
            verification_text = self.evidence.prepare(
                call_id, decision.ref, decision.evidence_event_id, decision.kind
            )
        if decision.kind == "disclose" or (
            decision.kind == "repeat_value" and not decision.ref.startswith("output.")
        ):
            field = policy.disclosure_for(decision.ref or "")
            mode = field.mode if field else "forbidden"
        elif decision.kind == "action":
            mode = policy.action_mode(decision.action or "")
            if decision.action == "accept_fee" and decision.amount is None:
                reason = "amount_required"
            if decision.amount is not None:
                amount = Decimal(0)
                try:
                    amount = Decimal(decision.amount)
                    limit = Decimal(str(policy.monetary_limit["amount"]))
                    valid = (
                        amount.is_finite()
                        and amount >= 0
                        and amount <= limit
                        and decision.currency == policy.monetary_limit["currency"]
                    )
                except (ValueError, InvalidOperation):
                    valid = False
                task = TaskDocument.model_validate_json(row["task_document"])
                if not valid:
                    reason = "monetary_limit"
                elif amount and mode == "allowed" and price_choice(task) == "pass_on":
                    mode = "requires_approval"
        if mode == "forbidden" or reason:
            self._event(
                call_id,
                "decision_blocked",
                {
                    "kind": decision.kind,
                    "ref": decision.ref,
                    "action": decision.action,
                    "reason": reason or "policy_forbidden",
                },
            )
            template = "polite_refusal"
            if decision.kind in {"disclose", "repeat_value"}:
                task = TaskDocument.model_validate_json(row["task_document"])
                template = task.conversation.exception_templates.protected_data_request
                self._event(
                    call_id,
                    "exception_template",
                    {"template_id": template, "audio_generated": False},
                )
            self._event(call_id, "caller", self.tts.render(template))
            return
        if mode == "requires_approval" and not approved:
            task = TaskDocument.model_validate_json(row["task_document"])
            pending = {
                "id": str(uuid.uuid4()),
                "decision": decision.model_dump(),
                "expires_at": self.clock() + task.human_control.approval_timeout_seconds,
            }
            self.db.connection.execute(
                "UPDATE simulation_calls SET pending = ? WHERE id = ?", (encoded(pending), call_id)
            )
            self._event(call_id, "approval_requested", pending)
            self._transition(call_id, "active.awaiting_approval")
            return
        if verification_text is not None:
            if decision.kind == "repeat_value":
                self._event(
                    call_id,
                    "disclosure",
                    {
                        "ref": decision.ref,
                        "synthetic": True,
                        "source": "verification_repeat",
                    },
                )
            event_id = self._event(
                call_id,
                "caller",
                {
                    "text": verification_text,
                    "verification_ref": decision.ref,
                    "synthetic": True,
                    "audio_generated": False,
                },
            )
            claim = EvidenceClaim(
                request_id="internal-evidence",
                operation="repeat" if decision.kind == "repeat_value" else "confirm",
                ref=decision.ref,
                event_id=event_id,
                quote=verification_text,
                expected_event_id=decision.evidence_event_id,
            )
            self._event(call_id, "verification_updated", self.evidence.apply(call_id, claim))
        elif decision.kind == "finish":
            self._finish(row, "completed", "simulation_finished")
        elif decision.kind == "disclose":
            self._event(call_id, "disclosure", {"ref": decision.ref, "synthetic": True})
            self._event(call_id, "caller", self.tts.render("synthetic_disclosure", (decision.ref,)))
        elif decision.kind == "action":
            self._event(call_id, "action_simulated", decision.model_dump())
            self._event(call_id, "caller", self.tts.render("action_simulated"))
        else:
            self._event(call_id, "caller", self.tts.render("continue_toward_goal"))

    def _finish(self, row: sqlite3.Row, state: str, reason: str) -> None:
        call_id = row["id"]
        if row["state"] in TERMINAL:
            return
        self._event(call_id, "playback_stopped", self.telephony.stop_audio())
        if reason != "simulation_finished":
            task = TaskDocument.model_validate_json(row["task_document"])
            template = task.conversation.exception_templates.emergency_end
            if reason in {
                "approval_timeout",
                "server_restart",
                "server_shutdown",
                "external_agent_disconnected",
                "external_agent_key_unavailable",
                "external_agent_turn_timeout",
                "external_agent_lease_timeout",
            }:
                template = task.conversation.exception_templates.external_agent_unavailable
            self._event(
                call_id, "exception_template", {"template_id": template, "audio_generated": False}
            )
        current = self.db.connection.execute(
            "SELECT state FROM simulation_calls WHERE id = ?", (call_id,)
        ).fetchone()[0]
        if current in {"ready", "dialing", "ringing"}:
            self.db.connection.execute(
                "UPDATE simulation_calls SET state = 'completing' WHERE id = ?", (call_id,)
            )
            self._event(call_id, "state_changed", {"from": current, "to": "completing"})
        else:
            self._transition(call_id, "completing")
        self._event(call_id, "hangup", {**self.telephony.hangup(), "reason": reason})
        self._transition(call_id, state)
        events = self.db.connection.execute(
            "SELECT id, kind, payload FROM simulation_events WHERE call_id = ? ORDER BY sequence",
            (call_id,),
        ).fetchall()
        task = TaskDocument.model_validate_json(row["task_document"])
        verification = self.evidence.projection(call_id, self._verification_refs(row))
        verification_by_ref = {entry["ref"]: entry for entry in verification}
        result = {
            "mode": "synthetic_text",
            "status": state,
            "reason": reason,
            "cost": "0",
            "duration_seconds": max(0, self.clock() - row["started_at"]),
            "real_world_outcome": "not_attempted",
            "task_success": "not_evaluated",
            "disclosures": [
                json.loads(e["payload"])["ref"] for e in events if e["kind"] == "disclosure"
            ],
            "actions": [
                json.loads(e["payload"])["action"]
                for e in events
                if e["kind"] == "action_simulated"
            ],
            "blocked_decisions": sum(e["kind"] == "decision_blocked" for e in events),
            "verification": verification,
            "output": {
                "summary_language": task.output.summary_language,
                "fields": {
                    name: {
                        "expected_type": expected_type,
                        "verification_ref": f"output.{name}",
                        "status": verification_by_ref.get(f"output.{name}", {}).get(
                            "status", "unavailable"
                        ),
                        "value_storage": "redacted_or_reference",
                    }
                    for name, expected_type in task.output.fields.items()
                },
            },
            "written_followup": {
                **task.written_followup.model_dump(),
                "agreement": "not_evaluated"
                if task.written_followup.mode != "disabled"
                else "disabled",
                "promised_timeframe": None,
                "delivery": "not_checked",
            },
            "success_criteria": [
                {"criterion": c, "status": "not_evaluated"} for c in task.objective.success_criteria
            ],
            "event_ids": [e["id"] for e in events],
        }
        self.db.connection.execute(
            """UPDATE simulation_calls
            SET pending = NULL, external_turn = NULL, external_turn_deadline = NULL, result = ?
            WHERE id = ?""",
            (encoded(result), call_id),
        )

    def _with_lease(self, result: dict, row: sqlite3.Row) -> dict:
        if row["external_lease_id"]:
            result["lease"] = {
                "lease_id": row["external_lease_id"],
                "expires_at": row["external_lease_expires_at"],
            }
        return result

    def _agent_key_available(self, account_id: str, key_id: str) -> bool:
        row = self.db.connection.execute(
            """SELECT k.expires_at, k.revoked_at
            FROM api_keys k JOIN accounts a ON a.id = k.account_id
            WHERE k.id = ? AND k.account_id = ? AND a.status = 'active'""",
            (key_id, account_id),
        ).fetchone()
        if not row or row["revoked_at"]:
            return False
        return (
            not row["expires_at"]
            or datetime.fromisoformat(row["expires_at"]).timestamp() > self.clock()
        )

    def _require_agent_key(self, account_id: str, key_id: str) -> None:
        if not self._agent_key_available(account_id, key_id):
            raise CallError("external_agent_key_unavailable", 403)

    def _owned(self, account_id: str, call_id: str) -> sqlite3.Row:
        row = self.db.connection.execute(
            "SELECT * FROM simulation_calls WHERE id = ? AND account_id = ?",
            (call_id, account_id),
        ).fetchone()
        if row is None:
            raise CallError("call_not_found", 404)
        return row

    def _command(self, call_id: str, request_id: str, payload: dict) -> bool:
        digest = hashlib.sha256(encoded(payload).encode()).hexdigest()
        previous = self.db.connection.execute(
            "SELECT content_hash FROM simulation_commands WHERE call_id = ? AND request_id = ?",
            (call_id, request_id),
        ).fetchone()
        if previous:
            if previous[0] != digest:
                raise CallError("idempotency_conflict")
            return False
        self.db.connection.execute(
            "INSERT INTO simulation_commands VALUES (?, ?, ?)", (call_id, request_id, digest)
        )
        return True

    def _transition(self, call_id: str, state: str) -> None:
        previous = self.db.connection.execute(
            "SELECT state FROM simulation_calls WHERE id = ?", (call_id,)
        ).fetchone()[0]
        if state not in TRANSITIONS.get(previous, set()):
            raise CallError("invalid_transition")
        self.db.connection.execute(
            "UPDATE simulation_calls SET state = ? WHERE id = ?", (state, call_id)
        )
        self._event(call_id, "state_changed", {"from": previous, "to": state})

    def _event(self, call_id: str, kind: str, payload: dict) -> str:
        sequence = self.db.connection.execute(
            "SELECT COALESCE(MAX(sequence), 0) + 1 FROM simulation_events WHERE call_id = ?",
            (call_id,),
        ).fetchone()[0]
        event_id = str(uuid.uuid4())
        self.db.connection.execute(
            "INSERT INTO simulation_events VALUES (?, ?, ?, ?, ?, ?)",
            (event_id, call_id, sequence, kind, encoded(payload), self.clock()),
        )
        return event_id
