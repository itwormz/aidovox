from __future__ import annotations

import pytest

from aidovox.storage.database import Database
from aidovox.telephony.runtime import RuntimeRegistry
from aidovox.voice import turn_log


@pytest.fixture
def database(tmp_path):
    database = Database(tmp_path / "test.sqlite3")
    database.open()
    yield database
    database.close()


def turn(session: str, number: int, at: float, pause: int = 900) -> dict:
    return {
        "session": session,
        "turn": number,
        "timestamp": at,
        "segment_to_first_pcm_ms": pause,
    }


def test_registry_saves_only_the_finished_call(database):
    registry = RuntimeRegistry()
    registry.save_metrics = lambda records: turn_log.save_turns(database, records)
    first, second, other = turn("a", 1, 10), turn("a", 2, 20), turn("b", 1, 15)
    for record in (first, other, second):
        registry.record_metrics(record)
    registry.drop("a")
    assert turn_log.recent_turns(database) == [first, second]
    registry.drop("b")
    assert turn_log.recent_turns(database) == [first, other, second]
    assert turn_log.call_turns(database, "a") == [second, first]


def test_a_failed_save_does_not_break_the_end_of_a_call():
    def broken(_records):
        raise OSError("disk full")

    registry = RuntimeRegistry()
    registry.save_metrics = broken
    registry.record_metrics(turn("a", 1, 10))
    registry.drop("a")


def test_old_timings_are_removed(database, monkeypatch):
    monkeypatch.setattr(turn_log, "KEEP", 2)
    turn_log.save_turns(database, [turn("a", number, number) for number in (1, 2, 3)])
    assert [record["turn"] for record in turn_log.recent_turns(database)] == [2, 3]


def test_troubles_count_the_period_only(database):
    turn_log.save_turns(
        database, [turn("a", 1, 10, 2000), turn("b", 1, 100, 2000), turn("b", 2, 101, 1500)]
    )
    for at in (10, 100, 120):
        turn_log.save_repeat(database, at)
    assert turn_log.troubles(database, 50) == {"repeats": [100, 120], "long_pauses": [100]}
