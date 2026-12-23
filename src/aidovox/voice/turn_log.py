"""Response times and repeated requests for the diagnostics screen. No speech or text is stored."""

import json

from ..storage.database import Database

KEEP = 5000
LONG_PAUSE_MS = 1500


def save_turns(db: Database, records: list[dict]) -> None:
    with db.transaction() as connection:
        connection.executemany(
            "INSERT OR REPLACE INTO call_turn_timings(session, turn, recorded_at, record)"
            " VALUES(?,?,?,?)",
            [(r["session"], r["turn"], r["timestamp"], json.dumps(r)) for r in records],
        )
        connection.execute(
            "DELETE FROM call_turn_timings WHERE rowid NOT IN"
            " (SELECT rowid FROM call_turn_timings ORDER BY recorded_at DESC LIMIT ?)",
            (KEEP,),
        )


def recent_turns(db: Database, limit: int = 200) -> list[dict]:
    """The latest turns, oldest first."""
    rows = db.connection.execute(
        "SELECT record FROM call_turn_timings ORDER BY recorded_at DESC LIMIT ?", (limit,)
    ).fetchall()
    return [json.loads(row["record"]) for row in reversed(rows)]


def call_turns(db: Database, session: str) -> list[dict]:
    """The saved turns of one call, newest first."""
    rows = db.connection.execute(
        "SELECT record FROM call_turn_timings WHERE session = ? ORDER BY recorded_at DESC",
        (session,),
    ).fetchall()
    return [json.loads(row["record"]) for row in rows]


def save_repeat(db: Database, at: float) -> None:
    with db.transaction() as connection:
        connection.execute("INSERT INTO voice_repeats(at) VALUES(?)", (at,))
        connection.execute("DELETE FROM voice_repeats WHERE at < ?", (at - 30 * 86400,))


def troubles(db: Database, since: float) -> dict[str, list[float]]:
    """When requests were repeated and when replies came late."""
    repeats = db.connection.execute("SELECT at FROM voice_repeats WHERE at >= ?", (since,))
    late = db.connection.execute(
        "SELECT recorded_at FROM call_turn_timings WHERE recorded_at >= ?"
        " AND json_extract(record, '$.segment_to_first_pcm_ms') > ?",
        (since, LONG_PAUSE_MS),
    )
    return {"repeats": [row[0] for row in repeats], "long_pauses": [row[0] for row in late]}
