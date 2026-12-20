from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from aidovox.results.verification import (
    EvidenceEvent,
    VerificationError,
    VerificationRecord,
    VerificationTracker,
)
from aidovox.storage.database import Database


class EvidenceClaim(BaseModel):
    """Human test annotation. Event identity, speaker and sequence are never client supplied."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    request_id: str = Field(min_length=8, max_length=128)
    operation: Literal["capture", "repeat", "confirm", "conflict"]
    ref: str = Field(min_length=1, max_length=256)
    event_id: str = Field(min_length=1, max_length=128)
    quote: str = Field(min_length=1, max_length=256)
    expected_event_id: str | None = Field(default=None, max_length=128)


def fingerprint(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def anchor(record: VerificationRecord) -> str:
    candidates = [(record.source_sequence, record.source_event_id)]
    for sequence, event_id in (
        (record.repeat_sequence, record.repeat_event_id),
        (record.confirmation_sequence, record.confirmation_event_id),
    ):
        if sequence is not None and event_id:
            candidates.append((sequence, event_id))
    # Conflicts always follow all prior evidence, including a previous confirmation.
    return record.conflict_event_id or max(candidates)[1]


class EvidenceLog:
    """Reconstruct verification from the append-only simulation journal; no second store."""

    def __init__(self, database: Database):
        self.db = database

    def latest(self, call_id: str, ref: str) -> dict | None:
        row = self.db.connection.execute(
            "SELECT payload FROM simulation_events WHERE call_id = ? "
            "AND kind = 'verification_updated' AND json_extract(payload, '$.ref') = ? "
            "ORDER BY sequence DESC LIMIT 1",
            (call_id, ref),
        ).fetchone()
        return json.loads(row[0]) if row else None

    def projection(self, call_id: str, refs: list[str]) -> list[dict]:
        results = []
        for ref in refs:
            saved = self.latest(call_id, ref)
            record = VerificationRecord.model_validate(saved["record"]) if saved else None
            results.append(
                {
                    "ref": ref,
                    "status": record.status if record else "unavailable",
                    "scope": "synthetic_text",
                    "record": record.model_dump() if record else None,
                    "anchor_event_id": anchor(record) if record else None,
                    "reason": None if record else "no_verified_evidence",
                }
            )
        return results

    def event(self, call_id: str, event_id: str, ref: str) -> tuple[EvidenceEvent, str]:
        row = self.db.connection.execute(
            "SELECT * FROM simulation_events WHERE call_id = ? AND id = ?", (call_id, event_id)
        ).fetchone()
        if not row or row["kind"] not in {"caller", "target"}:
            raise VerificationError("Evidence must be a conversation event of this call")
        payload = json.loads(row["payload"])
        if payload.get("verification_ref", ref) != ref:
            raise VerificationError("Event belongs to another field")
        text = payload.get("text") or payload.get("synthetic_values", {}).get(ref)
        if not isinstance(text, str):
            raise VerificationError("Event has no quoted value or confirmation")
        return EvidenceEvent(
            id=row["id"],
            sequence=row["sequence"],
            participant=row["kind"],
            timestamp=datetime.fromtimestamp(row["created_at"], UTC).isoformat(),
        ), text

    def apply(self, call_id: str, claim: EvidenceClaim) -> dict:
        event, text = self.event(call_id, claim.event_id, claim.ref)
        if not claim.quote.strip() or claim.quote not in text:
            raise VerificationError("Quote must occur in the persisted event")
        saved = self.latest(call_id, claim.ref)
        record = VerificationRecord.model_validate(saved["record"]) if saved else None
        if claim.expected_event_id != (anchor(record) if record else None):
            raise VerificationError("Verification changed since the claim was prepared")
        if record:
            previous, _ = self.event(call_id, anchor(record), claim.ref)
            recapturing_correction = (
                claim.operation == "capture"
                and record.status == "conflicting"
                and event.id == record.conflict_event_id
            )
            if event.sequence <= previous.sequence and not recapturing_correction:
                raise VerificationError("Evidence must follow the latest verification event")
        event = event.model_copy(update={"value_fingerprint": fingerprint(claim.quote)})
        if claim.operation == "capture":
            if record and record.status != "conflicting":
                raise VerificationError("Record already exists; mark a correction as conflicting")
            record = VerificationTracker.capture(
                claim.ref, fingerprint(claim.quote), event, value_storage="redacted"
            )
            span = [text.index(claim.quote), text.index(claim.quote) + len(claim.quote)]
        else:
            if not record:
                raise VerificationError("Capture a value first")
            span = saved["source_span"]
            if claim.operation == "repeat":
                record = VerificationTracker.repeat(record, event)
            elif claim.operation == "confirm":
                # A narrow fixture language, not a natural-language verification model.
                affirmative = {
                    "yes",
                    "yes.",
                    "correct",
                    "correct.",
                    "confirmed",
                    "confirmed.",
                    "да",
                    "да.",
                    "верно",
                    "верно.",
                    "подтверждаю",
                    "подтверждаю.",
                }
                if (
                    text.strip() != claim.quote.strip()
                    or text.strip().casefold() not in affirmative
                ):
                    raise VerificationError("Confirmation must be an unambiguous test affirmation")
                record = VerificationTracker.confirm(
                    record, event.model_copy(update={"value_fingerprint": None})
                )
            else:
                record = VerificationTracker.mark_conflicting(record, event)
        return {"ref": claim.ref, "record": record.model_dump(), "source_span": span}

    def prepare(self, call_id: str, ref: str, event_id: str | None, operation: str) -> str:
        saved = self.latest(call_id, ref)
        if not saved:
            raise VerificationError("Capture a value first")
        record = VerificationRecord.model_validate(saved["record"])
        if event_id != anchor(record):
            raise VerificationError("Decision must reference current evidence")
        if operation == "repeat_value":
            if record.status != "captured" or record.source_participant != "target":
                raise VerificationError("Only the other participant can repeat a captured value")
            _, source_text = self.event(call_id, record.source_event_id, ref)
            start, end = saved["source_span"]
            value = source_text[start:end]
            if fingerprint(value) != record.value_fingerprint:
                raise VerificationError("Stored evidence is inconsistent")
            return value
        if record.status != "repeated" or record.source_participant != "caller":
            raise VerificationError("Only the source participant can confirm the repetition")
        return "Confirmed."
