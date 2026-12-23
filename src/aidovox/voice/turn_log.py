"""Response times and repeated requests for the diagnostics screen. No speech or text is stored."""

import json
import time

from ..storage.database import Database

KEEP = 5000
KEEP_CALLS = 1000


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


def save_issues(db: Database, session: str, issues: list[dict], started: float) -> None:
    """Keep what went wrong in a finished call; an empty list means nothing did.

    Requests to the voice services that were repeated since ``started`` belong to it too.
    """
    with db.transaction() as connection:
        [repeats] = connection.execute(
            "SELECT COUNT(*) FROM voice_repeats WHERE at >= ?", (started,)
        ).fetchone()
        connection.execute(
            "INSERT OR REPLACE INTO call_issues(session, recorded_at, issues) VALUES(?, ?, ?)",
            (session, time.time(), json.dumps([*issues, *[{"kind": "retry"}] * repeats])),
        )
        connection.execute(
            "DELETE FROM call_issues WHERE session NOT IN"
            " (SELECT session FROM call_issues ORDER BY recorded_at DESC LIMIT ?)",
            (KEEP_CALLS,),
        )


def saved_issues(db: Database) -> dict[str, list[dict]]:
    """The issues of each checked call by session."""
    rows = db.connection.execute("SELECT session, issues FROM call_issues")
    return {row[0]: json.loads(row[1]) for row in rows}
