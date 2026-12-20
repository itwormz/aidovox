import pytest

from aidovox.results.verification import (
    EvidenceEvent,
    VerificationError,
    VerificationTracker,
)


def _event(
    event_id: str, sequence: int, participant: str, fingerprint: str | None
) -> EvidenceEvent:
    return EvidenceEvent(
        id=event_id,
        sequence=sequence,
        participant=participant,
        timestamp=f"2099-01-01T00:00:{sequence:02d}+00:00",
        value_fingerprint=fingerprint,
    )


def test_value_requires_ordered_evidence_from_alternating_participants() -> None:
    captured = VerificationTracker.capture(
        "output.case_number",
        "fingerprint-one",
        _event("source", 10, "target", "fingerprint-one"),
        value_storage="redacted",
    )
    repeated = VerificationTracker.repeat(
        captured, _event("repeat", 11, "caller", "fingerprint-one")
    )
    confirmed = VerificationTracker.confirm(
        repeated, _event("confirmation", 12, "target", "fingerprint-one")
    )

    assert captured.status == "captured"
    assert repeated.status == "repeated"
    assert confirmed.status == "confirmed"
    assert confirmed.confirmation_event_id == "confirmation"


@pytest.mark.parametrize(
    ("operation", "event", "message"),
    [
        (
            "repeat",
            _event("same-side", 11, "target", "fingerprint-one"),
            "other participant",
        ),
        ("repeat", _event("old", 9, "caller", "fingerprint-one"), "strictly ordered"),
    ],
)
def test_invalid_repeat_evidence_is_rejected(
    operation: str, event: EvidenceEvent, message: str
) -> None:
    record = VerificationTracker.capture(
        "output.case_number",
        "fingerprint-one",
        _event("source", 10, "target", "fingerprint-one"),
        value_storage="redacted",
    )

    with pytest.raises(VerificationError, match=message):
        getattr(VerificationTracker, operation)(record, event)


def test_mismatched_repetition_becomes_conflicting() -> None:
    record = VerificationTracker.capture(
        "context.facts.reference",
        "fingerprint-one",
        _event("source", 1, "caller", "fingerprint-one"),
        value_storage="field_reference",
    )
    conflict = VerificationTracker.repeat(
        record, _event("mismatch", 2, "target", "fingerprint-two")
    )

    assert conflict.status == "conflicting"
    assert conflict.conflict_event_id == "mismatch"


def test_unavailable_requires_a_reason() -> None:
    record = VerificationTracker.capture(
        "output.case_number",
        "fingerprint-one",
        _event("source", 1, "target", "fingerprint-one"),
        value_storage="redacted",
    )
    with pytest.raises(VerificationError, match="reason"):
        VerificationTracker.mark_unavailable(record, "")

    unavailable = VerificationTracker.mark_unavailable(record, "Not provided")
    assert unavailable.status == "unavailable"
