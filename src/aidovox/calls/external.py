from __future__ import annotations

import hashlib
import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from aidovox.tasks.schema import JsonScalar, TaskDocument

from .fakes import TestDecision
from .service import TERMINAL, CallError, SimulationService


class DialogueDecision(BaseModel):
    """Working result from an agent; reasoning traces are neither requested nor stored."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    kind: Literal[
        "continue", "disclose", "action", "finish", "repeat_value", "confirm_value", "off_topic"
    ]
    confidence: float = Field(ge=0, le=1)
    reason: str = Field(min_length=1, max_length=500)
    ref: str | None = Field(default=None, max_length=256)
    action: str | None = Field(default=None, max_length=128)
    amount: str | None = Field(default=None, max_length=32)
    currency: str | None = Field(default=None, max_length=12)
    evidence_event_id: str | None = Field(default=None, max_length=128)
    proposed_text: str | None = Field(default=None, max_length=4000)
    dtmf: str | None = Field(default=None, min_length=1, max_length=64, pattern=r"^[0-9A-D*#]+$")
    extracted_facts: dict[str, JsonScalar] = Field(default_factory=dict)
    state_update: dict[str, JsonScalar] = Field(default_factory=dict)

    @field_validator("reason")
    @classmethod
    def visible_reason(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("reason must contain visible text")
        return value


class ExternalAgentService:
    def __init__(self, simulations: SimulationService):
        self.simulations = simulations

    def claim(self, account_id: str, key_id: str, call_id: str) -> dict:
        self.simulations.tick()
        with self.simulations.db.transaction():
            row = self._lease_row(account_id, key_id, call_id)
            task = self._task(row)
            expires_at = (
                self.simulations.clock() + task.runtime.external_agent.lease_timeout_seconds
            )
            self.simulations.db.connection.execute(
                "UPDATE simulation_calls SET external_lease_expires_at = ? WHERE id = ?",
                (expires_at, call_id),
            )
            return {"lease_id": row["external_lease_id"], "expires_at": expires_at}

    def heartbeat(self, account_id: str, key_id: str, call_id: str, lease_id: str) -> dict:
        self.simulations.tick()
        with self.simulations.db.transaction():
            row = self._lease_row(account_id, key_id, call_id, lease_id)
            expires_at = (
                self.simulations.clock()
                + self._task(row).runtime.external_agent.lease_timeout_seconds
            )
            self.simulations.db.connection.execute(
                "UPDATE simulation_calls SET external_lease_expires_at = ? WHERE id = ?",
                (expires_at, call_id),
            )
            return {"lease_id": lease_id, "expires_at": expires_at}

    def wait(
        self, account_id: str, key_id: str, call_id: str, lease_id: str, after: int = 0
    ) -> dict:
        if after < 0:
            raise CallError("invalid_request", 422)
        self.simulations.tick()
        row = self._lease_row(account_id, key_id, call_id, lease_id)
        call = self.simulations.get(account_id, call_id, after=after)
        task = self._task(row)
        return {
            "call_id": call_id,
            "state": call["state"],
            "events": call["events"],
            "turn": json.loads(row["external_turn"]) if row["external_turn"] else None,
            "policy": {"fields": call["fields"], "actions": call["actions"]},
            "guidance": {
                "objective": task.objective.model_dump(mode="json"),
                "conversation": task.conversation.model_dump(mode="json"),
            },
        }

    def submit(
        self,
        account_id: str,
        key_id: str,
        call_id: str,
        lease_id: str,
        turn_id: str,
        request_id: str,
        decision: DialogueDecision,
    ) -> dict:
        self.simulations.tick()
        with self.simulations.db.transaction():
            row = self._lease_row(account_id, key_id, call_id, lease_id, allow_terminal=True)
            payload = {"turn_id": turn_id, "decision": decision.model_dump(mode="json")}
            if not self.simulations._command(call_id, request_id, {"external_turn": payload}):
                return self.simulations.get(account_id, call_id)
            if row["state"] in TERMINAL:
                raise CallError("call_is_terminal")
            if row["state"] != "active.agent":
                raise CallError("turn_not_available")
            turn = json.loads(row["external_turn"]) if row["external_turn"] else None
            if not turn or turn["turn_id"] != turn_id:
                raise CallError("external_turn_stale")
            if decision.dtmf is not None:
                raise CallError("external_dtmf_not_supported", 422)
            token = f"{{{{{decision.ref}}}}}" if decision.ref else None
            supported_text = (
                decision.proposed_text is None
                or (
                    decision.kind == "continue" and decision.proposed_text == "continue_toward_goal"
                )
                or (
                    decision.kind in {"disclose", "repeat_value"}
                    and decision.proposed_text == token
                )
            )
            if not supported_text:
                raise CallError("external_speech_not_supported", 422)
            selected = TestDecision.model_validate(
                decision.model_dump(
                    include={
                        "kind",
                        "ref",
                        "action",
                        "amount",
                        "currency",
                        "evidence_event_id",
                    }
                )
            )
            self.simulations.db.connection.execute(
                "UPDATE simulation_calls SET external_turn = NULL, external_turn_deadline = NULL "
                "WHERE id = ?",
                (call_id,),
            )
            decision_hash = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
            self.simulations._event(
                call_id,
                "external_agent_decision",
                {
                    "turn_id": turn_id,
                    "decision_hash": decision_hash,
                    "kind": decision.kind,
                    "confidence": decision.confidence,
                    "proposed_text": decision.proposed_text is not None,
                    "dtmf": decision.dtmf is not None,
                    "extracted_facts": len(decision.extracted_facts),
                    "state_update": len(decision.state_update),
                },
            )
            self.simulations._decide(row, selected)
        return self.simulations.get(account_id, call_id)

    def disconnect(self, account_id: str, key_id: str, call_id: str, lease_id: str) -> dict:
        self.simulations.tick()
        with self.simulations.db.transaction():
            row = self._lease_row(account_id, key_id, call_id, lease_id)
            self.simulations._finish(row, "failed", "external_agent_disconnected")
        return self.simulations.get(account_id, call_id)

    def _lease_row(
        self,
        account_id: str,
        key_id: str,
        call_id: str,
        lease_id: str | None = None,
        *,
        allow_terminal: bool = False,
    ):
        row = self.simulations._owned(account_id, call_id)
        if row["state"] in TERMINAL and not allow_terminal:
            raise CallError("call_is_terminal")
        if self._task(row).runtime.dialogue_driver != "external_agent":
            raise CallError("external_agent_not_enabled")
        self.simulations._require_agent_key(account_id, key_id)
        if row["external_agent_key_id"] != key_id or (
            lease_id is not None and row["external_lease_id"] != lease_id
        ):
            raise CallError("external_agent_mismatch", 403)
        return row

    @staticmethod
    def _task(row):
        return TaskDocument.model_validate_json(row["task_document"])
