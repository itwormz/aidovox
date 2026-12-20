from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from aidovox.calls.scheduler import evaluate_schedule
from aidovox.tasks.schema import AllowedWindow, Schedule

BERLIN = ZoneInfo("Europe/Berlin")


def schedule(**overrides) -> Schedule:
    values: dict[str, object] = {
        "timezone": "Europe/Berlin",
        "not_before": None,
        "expires_at": "2026-12-31T00:00:00+00:00",
        "allowed_window": AllowedWindow(
            days=["mon", "tue", "wed", "thu", "fri"], start_local="09:00", end_local="17:00"
        ),
        "when_missed": "next_allowed_window",
    }
    values.update(overrides)
    return Schedule(**values)


def test_due_inside_window():
    assert evaluate_schedule(schedule(), datetime(2026, 1, 5, 10, 0, tzinfo=BERLIN)).state == "due"


def test_not_before_blocks_early_attempt():
    decision = evaluate_schedule(
        schedule(not_before="2026-01-05T12:00:00+00:00"),
        datetime(2026, 1, 5, 10, 0, tzinfo=BERLIN),
    )
    assert decision.state == "not_before" and decision.next_allowed


def test_expired_after_deadline():
    decision = evaluate_schedule(
        schedule(expires_at="2026-01-05T00:00:00+00:00"),
        datetime(2026, 1, 6, 10, 0, tzinfo=BERLIN),
    )
    assert decision.state == "expired"


def test_outside_window_reports_next_allowed():
    decision = evaluate_schedule(schedule(), datetime(2026, 1, 5, 20, 0, tzinfo=BERLIN))
    assert decision.state == "outside_window"
    assert decision.when_missed == "next_allowed_window"
    assert decision.next_allowed and "2026-01-06" in decision.next_allowed


def test_window_respects_dst_offset_change():
    # 2026-03-30 is Monday after the European DST switch; local 10:00 is still in-window.
    assert evaluate_schedule(schedule(), datetime(2026, 3, 30, 10, 0, tzinfo=BERLIN)).state == "due"
