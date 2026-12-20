from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Participant = Literal["caller", "target"]
VerificationStatus = Literal["captured", "repeated", "confirmed", "conflicting", "unavailable"]


class VerificationError(ValueError):
    """An evidence transition is inconsistent with the verification contract."""


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class EvidenceEvent(StrictModel):
    id: str
    sequence: int = Field(ge=0)
    participant: Participant
    timestamp: str
    value_fingerprint: str | None = None
    stt_confidence: float | None = Field(default=None, ge=0, le=1)


class VerificationRecord(StrictModel):
    field_ref: str
    value_storage: Literal["field_reference", "redacted"]
    value_fingerprint: str
    source_event_id: str
    source_participant: Participant
    source_sequence: int
    source_timestamp: str
    source_stt_confidence: float | None = None
    status: VerificationStatus
    repeat_event_id: str | None = None
    repeat_participant: Participant | None = None
    repeat_sequence: int | None = None
    confirmation_event_id: str | None = None
    confirmation_sequence: int | None = None
    conflict_event_id: str | None = None
    unavailable_reason: str | None = None


class VerificationTracker:
    @staticmethod
    def capture(
        field_ref: str,
        value_fingerprint: str,
        source: EvidenceEvent,
        *,
        value_storage: Literal["field_reference", "redacted"],
    ) -> VerificationRecord:
        if not field_ref or not value_fingerprint:
            raise VerificationError("Field reference and value fingerprint are required")
        if source.value_fingerprint and source.value_fingerprint != value_fingerprint:
            raise VerificationError("Source evidence does not match the captured value")
        return VerificationRecord(
            field_ref=field_ref,
            value_storage=value_storage,
            value_fingerprint=value_fingerprint,
            source_event_id=source.id,
            source_participant=source.participant,
            source_sequence=source.sequence,
            source_timestamp=source.timestamp,
            source_stt_confidence=source.stt_confidence,
            status="captured",
        )

    @staticmethod
    def repeat(record: VerificationRecord, event: EvidenceEvent) -> VerificationRecord:
        _require_status(record, "captured")
        _require_later(record.source_sequence, event)
        if event.participant == record.source_participant:
            raise VerificationError("The other participant must repeat the value")
        if event.value_fingerprint != record.value_fingerprint:
            return record.model_copy(
                update={
                    "status": "conflicting",
                    "conflict_event_id": event.id,
                }
            )
        return record.model_copy(
            update={
                "status": "repeated",
                "repeat_event_id": event.id,
                "repeat_participant": event.participant,
                "repeat_sequence": event.sequence,
            }
        )

    @staticmethod
    def confirm(record: VerificationRecord, event: EvidenceEvent) -> VerificationRecord:
        _require_status(record, "repeated")
        if record.repeat_sequence is None or record.repeat_participant is None:
            raise VerificationError("Repeat evidence is incomplete")
        _require_later(record.repeat_sequence, event)
        if event.participant == record.repeat_participant:
            raise VerificationError("A participant cannot confirm its own repetition")
        if event.value_fingerprint and event.value_fingerprint != record.value_fingerprint:
            return record.model_copy(
                update={
                    "status": "conflicting",
                    "conflict_event_id": event.id,
                }
            )
        return record.model_copy(
            update={
                "status": "confirmed",
                "confirmation_event_id": event.id,
                "confirmation_sequence": event.sequence,
            }
        )

    @staticmethod
    def mark_conflicting(record: VerificationRecord, event: EvidenceEvent) -> VerificationRecord:
        if record.status == "unavailable":
            raise VerificationError(f"Cannot mark a {record.status} value as conflicting")
        latest_sequence = (
            record.confirmation_sequence or record.repeat_sequence or record.source_sequence
        )
        _require_later(latest_sequence, event)
        return record.model_copy(update={"status": "conflicting", "conflict_event_id": event.id})

    @staticmethod
    def mark_unavailable(record: VerificationRecord, reason: str) -> VerificationRecord:
        if record.status == "confirmed":
            raise VerificationError("A confirmed value cannot become unavailable")
        if not reason.strip():
            raise VerificationError("Unavailable reason is required")
        return record.model_copy(
            update={"status": "unavailable", "unavailable_reason": reason.strip()}
        )


def _require_status(record: VerificationRecord, expected: VerificationStatus) -> None:
    if record.status != expected:
        raise VerificationError(f"Expected {expected}, got {record.status}")


def _require_later(previous_sequence: int, event: EvidenceEvent) -> None:
    if event.sequence <= previous_sequence:
        raise VerificationError("Evidence events must be strictly ordered")
