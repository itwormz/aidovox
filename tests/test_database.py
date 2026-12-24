import contextlib
import sqlite3
import stat
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

import aidovox.storage.database as database_module
from aidovox.storage.database import MIGRATIONS, Database


def test_database_initializes_privately_and_restarts(tmp_path: Path) -> None:
    path = tmp_path / "runtime" / "instance.sqlite3"

    first = Database(path)
    first.open()
    assert first.ping()
    assert first.schema_version() == MIGRATIONS[-1][0]
    assert first.connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    assert first.connection.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    first.close()

    assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700
    assert stat.S_IMODE(path.stat().st_mode) == 0o600

    second = Database(path)
    second.open()
    assert second.schema_version() == MIGRATIONS[-1][0]
    assert second.connection.execute("SELECT COUNT(*) FROM schema_migrations").fetchone()[0] == len(
        MIGRATIONS
    )
    second.close()


def test_failed_migration_rolls_back_ddl_and_version(tmp_path, monkeypatch):
    database = Database(tmp_path / "instance.sqlite3")
    database.open()
    original = database.schema_version()
    monkeypatch.setattr(
        database_module,
        "MIGRATIONS",
        (
            *MIGRATIONS,
            (
                original + 1,
                """
        CREATE TABLE partial_migration (id INTEGER);
        INSERT INTO missing_table VALUES (1);
    """,
            ),
        ),
    )
    try:
        with pytest.raises(sqlite3.OperationalError):
            database._migrate()
        assert database.schema_version() == original
        assert (
            database.connection.execute(
                "SELECT name FROM sqlite_master WHERE name = 'partial_migration'"
            ).fetchone()
            is None
        )
    finally:
        database.close()


def test_nested_transaction_is_undone_with_the_outer_one(tmp_path):
    database = Database(tmp_path / "instance.sqlite3")
    database.open()
    try:
        with pytest.raises(RuntimeError), database.transaction():
            with database.transaction() as connection:
                connection.execute("CREATE TABLE probe(value TEXT)")
            raise RuntimeError
        with pytest.raises(sqlite3.OperationalError):
            database.connection.execute("SELECT * FROM probe")
        with database.transaction() as connection:
            connection.execute("CREATE TABLE probe(value TEXT)")
        assert not database.connection.in_transaction
    finally:
        database.close()


def test_library_metadata_upgrade_preserves_legacy_data(tmp_path, monkeypatch):
    database = Database(tmp_path / "instance.sqlite3")
    with monkeypatch.context() as legacy:
        legacy.setattr(database_module, "MIGRATIONS", MIGRATIONS[:5])
        database.open()
    try:
        with database.transaction() as connection:
            connection.execute(
                "INSERT INTO accounts VALUES "
                "('account', 'Synthetic', 'synthetic', 'unused', 'user', 'active', 'old', 'old')"
            )
            connection.execute(
                "INSERT INTO identity_fields VALUES "
                "('field', 'account', 'owner-account', 'name', 'first_name', 'Name', "
                "'SYNTHETIC_SECRET', NULL, '2020-01-01T00:00:00Z', 1, 'old', 'old')"
            )
            connection.execute(
                "INSERT INTO call_tasks VALUES "
                "('task', 'account', 'Synthetic', 'draft', 1, 'old', 'old')"
            )
            connection.execute(
                "INSERT INTO task_revisions VALUES "
                "('revision', 'task', 'account', 1, '{}', 'original-hash', 'old')"
            )
        database._migrate()
        row = database.connection.execute("SELECT * FROM identity_fields").fetchone()
        assert row["value"] == "SYNTHETIC_SECRET"
        assert row["confirmed_at"] == "2020-01-01T00:00:00Z"
        assert row["confirmed_by"] is None
        revision = database.connection.execute("SELECT * FROM task_revisions").fetchone()
        assert revision["document"] == "{}" and revision["content_hash"] == "original-hash"
        assert revision["effective_disclosures"] is None
        assert database.schema_version() == MIGRATIONS[-1][0]
    finally:
        database.close()


def test_database_from_a_newer_version_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "instance.sqlite3"
    database = Database(path)
    database.open()
    database.connection.execute(
        "INSERT INTO schema_migrations(version) VALUES (?)", (MIGRATIONS[-1][0] + 1,)
    )
    database.connection.commit()
    database.close()
    with pytest.raises(RuntimeError, match="newer AidoVox version"):
        Database(path).open()


def test_threads_never_get_each_others_rows(tmp_path):
    database = Database(tmp_path / "shared.sqlite3")
    database.open()
    with database.transaction() as connection:
        connection.execute("CREATE TABLE words (id INTEGER PRIMARY KEY, word TEXT)")
        for number in range(8):
            connection.execute("INSERT INTO words VALUES (?, ?)", (number, f"word {number}"))
    wrong = []

    def read(number: int) -> None:
        for _ in range(2000):
            row = database.connection.execute(
                "SELECT word FROM words WHERE id = ?", (number,)
            ).fetchone()
            if row is None or row["word"] != f"word {number}":
                wrong.append((number, row and row["word"]))

    with ThreadPoolExecutor(8) as pool:
        list(pool.map(read, range(8)))
    database.close()
    assert wrong == []


def test_closing_waits_for_background_reads(tmp_path):
    for _ in range(20):
        database = Database(tmp_path / "closing.sqlite3")
        database.open()
        started = threading.Event()

        def read(database=database, started=started) -> None:
            with contextlib.suppress(RuntimeError, sqlite3.ProgrammingError):
                while True:
                    database.connection.execute("SELECT * FROM schema_migrations").fetchall()
                    started.set()

        threads = [threading.Thread(target=read) for _ in range(4)]
        for thread in threads:
            thread.start()
        assert started.wait(5)
        database.close()
        for thread in threads:
            thread.join(5)
        assert not any(thread.is_alive() for thread in threads)


def test_a_reader_does_not_see_unfinished_changes(tmp_path):
    database = Database(tmp_path / "dirty.sqlite3")
    database.open()
    seen = []

    def count() -> None:
        query = "SELECT COUNT(*) FROM schema_migrations WHERE version = 99999"
        seen.append(database.connection.execute(query).fetchone()[0])

    reader = threading.Thread(target=count)
    with contextlib.suppress(ValueError), database.transaction() as connection:
        connection.execute("INSERT INTO schema_migrations(version) VALUES (99999)")
        reader.start()
        reader.join(0.2)
        raise ValueError
    reader.join(5)
    database.close()
    assert seen == [0]
