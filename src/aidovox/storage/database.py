from __future__ import annotations

import sqlite3
import threading
from collections import deque
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Self

from .filesystem import ensure_private_directory, ensure_private_file

MIGRATIONS: tuple[tuple[int, str], ...] = (
    (
        1,
        """
        CREATE TABLE instance_metadata (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        """,
    ),
    (
        2,
        """
        CREATE TABLE accounts (
            id TEXT PRIMARY KEY,
            username TEXT NOT NULL,
            username_normalized TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK (role IN ('administrator', 'user')),
            status TEXT NOT NULL CHECK (status IN ('pending', 'active', 'disabled')),
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE UNIQUE INDEX one_administrator
            ON accounts(role)
            WHERE role = 'administrator';

        CREATE TABLE web_sessions (
            id TEXT PRIMARY KEY,
            account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
            token_hash TEXT NOT NULL UNIQUE,
            csrf_token TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            created_at TEXT NOT NULL,
            last_used_at TEXT NOT NULL,
            revoked_at TEXT
        );

        CREATE INDEX web_sessions_account_id ON web_sessions(account_id);

        CREATE TABLE api_keys (
            id TEXT PRIMARY KEY,
            account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
            name TEXT NOT NULL,
            prefix TEXT NOT NULL,
            token_hash TEXT NOT NULL UNIQUE,
            scopes TEXT NOT NULL,
            expires_at TEXT,
            created_at TEXT NOT NULL,
            last_used_at TEXT,
            revoked_at TEXT
        );

        CREATE INDEX api_keys_account_id ON api_keys(account_id);

        INSERT INTO instance_metadata(key, value)
        VALUES ('registration_mode', 'closed')
        ON CONFLICT(key) DO NOTHING;
        """,
    ),
    (
        3,
        """
        CREATE TABLE person_profiles (
            id TEXT PRIMARY KEY,
            account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
            kind TEXT NOT NULL CHECK (kind IN ('owner', 'represented')),
            display_name TEXT NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE UNIQUE INDEX one_owner_profile_per_account
            ON person_profiles(account_id)
            WHERE kind = 'owner';
        CREATE INDEX person_profiles_account_id ON person_profiles(account_id);

        CREATE TABLE identity_fields (
            id TEXT PRIMARY KEY,
            account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
            person_id TEXT NOT NULL REFERENCES person_profiles(id) ON DELETE CASCADE,
            reference_key TEXT NOT NULL,
            field_type TEXT NOT NULL,
            label TEXT NOT NULL,
            value TEXT NOT NULL,
            expires_at TEXT,
            confirmed_at TEXT,
            version INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE(person_id, reference_key)
        );

        CREATE INDEX identity_fields_account_id ON identity_fields(account_id);
        CREATE INDEX identity_fields_person_id ON identity_fields(person_id);

        CREATE TABLE data_groups (
            id TEXT PRIMARY KEY,
            account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
            person_id TEXT NOT NULL REFERENCES person_profiles(id) ON DELETE CASCADE,
            reference_key TEXT NOT NULL,
            name TEXT NOT NULL,
            description TEXT,
            search_tags TEXT NOT NULL DEFAULT '[]',
            version INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE(person_id, reference_key)
        );

        CREATE INDEX data_groups_account_id ON data_groups(account_id);
        CREATE INDEX data_groups_person_id ON data_groups(person_id);

        CREATE TABLE data_group_members (
            group_id TEXT NOT NULL REFERENCES data_groups(id) ON DELETE CASCADE,
            field_id TEXT NOT NULL REFERENCES identity_fields(id) ON DELETE CASCADE,
            position INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY(group_id, field_id)
        );

        CREATE TRIGGER data_group_member_scope_insert
        BEFORE INSERT ON data_group_members
        WHEN NOT EXISTS (
            SELECT 1
            FROM data_groups g
            JOIN identity_fields f
              ON f.id = NEW.field_id
             AND f.account_id = g.account_id
             AND f.person_id = g.person_id
            WHERE g.id = NEW.group_id
        )
        BEGIN
            SELECT RAISE(ABORT, 'group and field must belong to the same person');
        END;

        CREATE TABLE call_tasks (
            id TEXT PRIMARY KEY,
            account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
            title TEXT NOT NULL,
            status TEXT NOT NULL CHECK (status IN ('draft', 'validating', 'ready', 'archived')),
            current_revision INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE INDEX call_tasks_account_id ON call_tasks(account_id);

        CREATE TABLE task_revisions (
            id TEXT PRIMARY KEY,
            task_id TEXT NOT NULL REFERENCES call_tasks(id) ON DELETE CASCADE,
            account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
            revision INTEGER NOT NULL,
            document TEXT NOT NULL,
            content_hash TEXT NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE(task_id, revision)
        );

        CREATE INDEX task_revisions_account_id ON task_revisions(account_id);

        CREATE TABLE preflight_snapshots (
            id TEXT PRIMARY KEY,
            task_id TEXT NOT NULL REFERENCES call_tasks(id) ON DELETE CASCADE,
            revision_id TEXT NOT NULL REFERENCES task_revisions(id) ON DELETE CASCADE,
            account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
            snapshot TEXT NOT NULL,
            created_at TEXT NOT NULL,
            invalidated_at TEXT
        );

        CREATE INDEX preflight_snapshots_task_id ON preflight_snapshots(task_id);
        CREATE INDEX preflight_snapshots_account_id ON preflight_snapshots(account_id);

        CREATE TABLE preflight_dependencies (
            snapshot_id TEXT NOT NULL REFERENCES preflight_snapshots(id) ON DELETE CASCADE,
            account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
            object_type TEXT NOT NULL CHECK (object_type IN ('person', 'field', 'group')),
            object_id TEXT NOT NULL,
            object_version INTEGER NOT NULL,
            PRIMARY KEY(snapshot_id, object_type, object_id)
        );

        CREATE INDEX preflight_dependencies_object
            ON preflight_dependencies(account_id, object_type, object_id);

        INSERT INTO person_profiles(
            id, account_id, kind, display_name, version, created_at, updated_at
        )
        SELECT 'owner-' || id, id, 'owner', username, 1, created_at, updated_at
        FROM accounts
        WHERE NOT EXISTS (
            SELECT 1 FROM person_profiles p
            WHERE p.account_id = accounts.id AND p.kind = 'owner'
        );

        CREATE TRIGGER create_owner_profile_after_account
        AFTER INSERT ON accounts
        BEGIN
            INSERT INTO person_profiles(
                id, account_id, kind, display_name, version, created_at, updated_at
            ) VALUES (
                'owner-' || NEW.id, NEW.id, 'owner', NEW.username, 1, NEW.created_at, NEW.updated_at
            );
        END;
        """,
    ),
    (
        4,
        """
        ALTER TABLE preflight_snapshots ADD COLUMN confirmed_at TEXT;
        CREATE TABLE simulation_calls (
            id TEXT PRIMARY KEY,
            account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
            task_id TEXT NOT NULL REFERENCES call_tasks(id) ON DELETE CASCADE,
            snapshot_id TEXT NOT NULL REFERENCES preflight_snapshots(id),
            idempotency_key TEXT NOT NULL,
            state TEXT NOT NULL,
            policy TEXT NOT NULL,
            task_document TEXT NOT NULL,
            started_at REAL NOT NULL,
            deadline REAL NOT NULL,
            pending TEXT,
            result TEXT,
            UNIQUE(account_id, idempotency_key)
        );
        CREATE UNIQUE INDEX one_active_simulation ON simulation_calls((1))
            WHERE state NOT IN ('completed', 'failed', 'cancelled');
        CREATE TABLE simulation_events (
            id TEXT PRIMARY KEY,
            call_id TEXT NOT NULL REFERENCES simulation_calls(id) ON DELETE CASCADE,
            sequence INTEGER NOT NULL,
            kind TEXT NOT NULL,
            payload TEXT NOT NULL,
            created_at REAL NOT NULL,
            UNIQUE(call_id, sequence)
        );
        CREATE TRIGGER immutable_simulation_event BEFORE UPDATE ON simulation_events
        BEGIN SELECT RAISE(ABORT, 'events are append-only'); END;
        CREATE TABLE simulation_commands (
            call_id TEXT NOT NULL REFERENCES simulation_calls(id) ON DELETE CASCADE,
            request_id TEXT NOT NULL,
            content_hash TEXT NOT NULL,
            PRIMARY KEY(call_id, request_id)
        );
        """,
    ),
    (
        5,
        """
        CREATE TABLE data_group_missing_fields (
            group_id TEXT NOT NULL REFERENCES data_groups(id) ON DELETE CASCADE,
            field_id TEXT NOT NULL,
            label TEXT NOT NULL,
            PRIMARY KEY(group_id, field_id)
        );
        """,
    ),
    (
        6,
        """
        ALTER TABLE identity_fields ADD COLUMN confirmed_by TEXT;
        ALTER TABLE task_revisions ADD COLUMN effective_disclosures TEXT;
        """,
    ),
    (
        7,
        """
        ALTER TABLE simulation_calls ADD COLUMN external_agent_key_id TEXT REFERENCES api_keys(id);
        ALTER TABLE simulation_calls ADD COLUMN external_lease_id TEXT;
        ALTER TABLE simulation_calls ADD COLUMN external_lease_expires_at REAL;
        ALTER TABLE simulation_calls ADD COLUMN external_turn TEXT;
        ALTER TABLE simulation_calls ADD COLUMN external_turn_deadline REAL;
        CREATE TABLE agent_commands (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            account_id TEXT NOT NULL,
            key_id TEXT NOT NULL,
            scopes TEXT NOT NULL,
            tool TEXT NOT NULL,
            outcome TEXT NOT NULL,
            created_at REAL NOT NULL
        );
        CREATE TRIGGER agent_commands_no_update BEFORE UPDATE ON agent_commands
        BEGIN SELECT RAISE(ABORT, 'agent commands are append-only'); END;
        """,
    ),
    (
        8,
        """
        CREATE TABLE voice_component_profiles (
            account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
            component TEXT NOT NULL CHECK (component IN ('stt', 'llm', 'tts')),
            source_kind TEXT NOT NULL
                CHECK (source_kind IN ('local_worker', 'local_endpoint', 'external_endpoint')),
            adapter TEXT NOT NULL,
            model_id TEXT NOT NULL,
            base_url TEXT,
            timeout_seconds INTEGER NOT NULL,
            headers TEXT NOT NULL DEFAULT '{}',
            credential_ref TEXT,
            credential_hint TEXT,
            state TEXT NOT NULL DEFAULT 'saved_untested',
            active INTEGER NOT NULL DEFAULT 0,
            capability TEXT,
            health TEXT,
            latency TEXT,
            tested_at TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            PRIMARY KEY (account_id, component)
        );
        """,
    ),
    (
        9,
        """
        ALTER TABLE voice_component_profiles ADD COLUMN voice TEXT;
        """,
    ),
    (
        10,
        """
        CREATE TABLE voice_latency_samples (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
            component TEXT NOT NULL CHECK (component IN ('stt', 'llm', 'tts')),
            metric TEXT NOT NULL,
            value_ms REAL NOT NULL,
            created_at REAL NOT NULL
        );
        CREATE INDEX voice_latency_samples_lookup
            ON voice_latency_samples(account_id, component, metric, created_at);
        """,
    ),
    (
        11,
        """
        CREATE TABLE voice_profiles (
            id TEXT PRIMARY KEY,
            account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
            display_name TEXT NOT NULL,
            consent_confirmed INTEGER NOT NULL DEFAULT 0,
            active INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE INDEX voice_profiles_account_id ON voice_profiles(account_id);

        CREATE TABLE voice_references (
            id TEXT PRIMARY KEY,
            profile_id TEXT NOT NULL REFERENCES voice_profiles(id) ON DELETE CASCADE,
            account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
            locale TEXT NOT NULL,
            artifact_path TEXT NOT NULL,
            transcript TEXT,
            duration_ms INTEGER NOT NULL,
            quality TEXT NOT NULL,
            status TEXT NOT NULL CHECK (status IN ('draft', 'verified', 'failed')),
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE INDEX voice_references_profile_id ON voice_references(profile_id);
        """,
    ),
    (
        12,
        """
        CREATE TABLE sip_profiles (
            account_id TEXT PRIMARY KEY REFERENCES accounts(id) ON DELETE CASCADE,
            name TEXT NOT NULL,
            host TEXT NOT NULL,
            port INTEGER NOT NULL,
            username TEXT NOT NULL,
            caller_id TEXT NOT NULL,
            transport TEXT NOT NULL,
            codecs TEXT NOT NULL,
            credential_ref TEXT,
            active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        """,
    ),
    (
        13,
        """
        CREATE TABLE artifacts (
            id TEXT PRIMARY KEY,
            account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
            kind TEXT NOT NULL,
            policy TEXT NOT NULL,
            content TEXT NOT NULL,
            relative_path TEXT NOT NULL,
            size INTEGER NOT NULL,
            created_at REAL NOT NULL,
            expires_at REAL
        );
        CREATE INDEX artifacts_expiry ON artifacts(expires_at);
        """,
    ),
    (
        14,
        """
        CREATE TABLE call_attempts (
            id TEXT PRIMARY KEY,
            account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
            task_id TEXT NOT NULL,
            revision_id TEXT NOT NULL,
            state TEXT NOT NULL,
            scheduled_for TEXT,
            reason TEXT,
            call_id TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE INDEX call_attempts_account_id ON call_attempts(account_id, created_at);
        """,
    ),
    (
        15,
        """
        CREATE TABLE field_types (
            account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
            key TEXT NOT NULL,
            label_ru TEXT NOT NULL,
            label_en TEXT NOT NULL,
            category TEXT NOT NULL,
            validator TEXT NOT NULL CHECK (validator IN ('text', 'phone', 'email', 'date')),
            builtin INTEGER NOT NULL DEFAULT 0,
            position INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            PRIMARY KEY (account_id, key)
        );
        """,
    ),
    (
        16,
        """
        ALTER TABLE voice_references ADD COLUMN recognized TEXT;
        ALTER TABLE voice_references ADD COLUMN match_ratio REAL;
        """,
    ),
    (
        17,
        """
        UPDATE identity_fields
        SET confirmed_at = COALESCE(confirmed_at, updated_at)
        WHERE confirmed_at IS NULL;
        """,
    ),
    (
        18,
        """
        CREATE TABLE assistant_preferences (
            account_id TEXT PRIMARY KEY REFERENCES accounts(id) ON DELETE CASCADE,
            settings TEXT NOT NULL
        );
        CREATE TABLE file_preferences (
            account_id TEXT PRIMARY KEY REFERENCES accounts(id) ON DELETE CASCADE,
            settings TEXT NOT NULL
        );
        ALTER TABLE preflight_snapshots ADD COLUMN recording_consent INTEGER NOT NULL DEFAULT 0;
        ALTER TABLE artifacts ADD COLUMN session_id TEXT;
        ALTER TABLE artifacts ADD COLUMN task_id TEXT;
        CREATE TABLE phone_lines (
            id TEXT PRIMARY KEY,
            account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
            profile TEXT NOT NULL,
            is_default INTEGER NOT NULL DEFAULT 0,
            UNIQUE(account_id, profile)
        );
        ALTER TABLE sip_profiles ADD COLUMN line_id TEXT;
        """,
    ),
    (
        19,
        """
        CREATE TABLE runtime_selection (
            account_id TEXT PRIMARY KEY REFERENCES accounts(id) ON DELETE CASCADE,
            snapshot_id TEXT NOT NULL
        );
        """,
    ),
    (20, "ALTER TABLE preflight_snapshots ADD COLUMN dial_id TEXT;"),
    (
        21,
        """
        CREATE TABLE dial_requests (
            id TEXT PRIMARY KEY,
            account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
            key_id TEXT NOT NULL,
            snapshot_id TEXT NOT NULL,
            task_id TEXT NOT NULL,
            reason TEXT NOT NULL DEFAULT '',
            state TEXT NOT NULL CHECK (state IN
                ('pending', 'dialing', 'rejected', 'expired', 'superseded')),
            call_id TEXT,
            created_at REAL NOT NULL,
            decided_at REAL
        );
        CREATE INDEX dial_requests_account_state ON dial_requests(account_id, state);
        """,
    ),
    (
        22,
        """
        CREATE TABLE balance_settings (
            account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
            source TEXT NOT NULL,
            threshold REAL,
            virtual_amount REAL,
            virtual_usage REAL,
            virtual_key TEXT,
            virtual_at TEXT,
            PRIMARY KEY (account_id, source)
        );
        """,
    ),
    (
        23,
        """
        CREATE TABLE call_titles (
            account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
            call_key TEXT NOT NULL,
            title TEXT NOT NULL,
            PRIMARY KEY (account_id, call_key)
        );
        CREATE TABLE transcript_translations (
            artifact_id TEXT NOT NULL REFERENCES artifacts(id) ON DELETE CASCADE,
            language TEXT NOT NULL,
            lines TEXT NOT NULL,
            PRIMARY KEY (artifact_id, language)
        );
        """,
    ),
    (
        24,
        """
        CREATE TABLE call_turn_timings (
            session TEXT NOT NULL,
            turn INTEGER NOT NULL,
            recorded_at REAL NOT NULL,
            record TEXT NOT NULL,
            PRIMARY KEY (session, turn)
        );
        CREATE TABLE voice_repeats (at REAL NOT NULL);
        """,
    ),
    (
        25,
        """
        CREATE TABLE call_issues (
            session TEXT PRIMARY KEY,
            recorded_at REAL NOT NULL,
            issues TEXT NOT NULL
        );
        """,
    ),
    (
        26,
        """
        DROP TABLE voice_repeats;
        ALTER TABLE artifacts ADD COLUMN revision_id TEXT;
        """,
    ),
    (
        27,
        # SQLite cannot change a CHECK: the tables are copied to allow "decision".
        """
        CREATE TABLE voice_component_profiles_new (
            account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
            component TEXT NOT NULL CHECK (component IN ('stt', 'llm', 'tts', 'decision')),
            source_kind TEXT NOT NULL
                CHECK (source_kind IN ('local_worker', 'local_endpoint', 'external_endpoint')),
            adapter TEXT NOT NULL,
            model_id TEXT NOT NULL,
            base_url TEXT,
            timeout_seconds INTEGER NOT NULL,
            headers TEXT NOT NULL DEFAULT '{}',
            credential_ref TEXT,
            credential_hint TEXT,
            state TEXT NOT NULL DEFAULT 'saved_untested',
            active INTEGER NOT NULL DEFAULT 0,
            capability TEXT,
            health TEXT,
            latency TEXT,
            tested_at TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            voice TEXT,
            PRIMARY KEY (account_id, component)
        );
        INSERT INTO voice_component_profiles_new
            (account_id, component, source_kind, adapter, model_id, base_url, timeout_seconds,
            headers, credential_ref, credential_hint, state, active, capability, health,
            latency, tested_at, created_at, updated_at, voice)
            SELECT account_id, component, source_kind, adapter, model_id, base_url, timeout_seconds,
            headers, credential_ref, credential_hint, state, active, capability, health,
            latency, tested_at, created_at, updated_at, voice
            FROM voice_component_profiles;
        DROP TABLE voice_component_profiles;
        ALTER TABLE voice_component_profiles_new RENAME TO voice_component_profiles;
        CREATE TABLE voice_latency_samples_new (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
            component TEXT NOT NULL CHECK (component IN ('stt', 'llm', 'tts', 'decision')),
            metric TEXT NOT NULL,
            value_ms REAL NOT NULL,
            created_at REAL NOT NULL
        );
        INSERT INTO voice_latency_samples_new
            (id, account_id, component, metric, value_ms, created_at)
            SELECT id, account_id, component, metric, value_ms, created_at
            FROM voice_latency_samples;
        DROP TABLE voice_latency_samples;
        ALTER TABLE voice_latency_samples_new RENAME TO voice_latency_samples;
        CREATE INDEX voice_latency_samples_lookup
            ON voice_latency_samples(account_id, component, metric, created_at);
        """,
    ),
    (
        28,
        # The user's order of sections; equal positions keep the order of creation.
        "ALTER TABLE data_groups ADD COLUMN position INTEGER NOT NULL DEFAULT 0;",
    ),
    (
        29,
        # The model is on the operator's computer; an open tab carries the requests.
        "ALTER TABLE voice_component_profiles ADD COLUMN via_browser INTEGER NOT NULL DEFAULT 0;",
    ),
    (
        30,
        # The app no longer runs models itself; such a profile must not look ready for a call.
        """
        UPDATE voice_component_profiles SET state = 'failed', active = 0, capability = NULL,
            health = '{"ok": false, "code": "unsupported_source", "latency_ms": null}'
            WHERE adapter IN ('faster_whisper', 'mlx_whisper', 'omnivoice');
        """,
    ),
    (
        31,
        # The user's order, switches and wording of the assistant's rules.
        "ALTER TABLE assistant_preferences ADD COLUMN rules TEXT;",
    ),
)


class _Rows(sqlite3.Cursor):
    """Holds the whole result, so nothing is read from the connection later."""

    def execute(self, sql: str, parameters: Any = (), /) -> Self:
        super().execute(sql, parameters)
        self._rows = deque(super().fetchall())
        return self

    def fetchone(self) -> Any:
        return self._rows.popleft() if self._rows else None

    def fetchall(self) -> list[Any]:
        rows = list(self._rows)
        self._rows.clear()
        return rows

    def __next__(self) -> Any:
        if not self._rows:
            raise StopIteration
        return self._rows.popleft()


class _SharedConnection(sqlite3.Connection):
    """One connection for all threads: a statement runs and is read by one at a time.

    Without that two threads could get each other's rows, and closing the connection
    under a running statement crashes the process. A reader also waits for a transaction
    of another thread instead of seeing its unfinished changes.
    """

    lock: threading.RLock

    def execute(self, sql: str, parameters: Any = (), /) -> sqlite3.Cursor:
        with self.lock:
            return self.cursor(_Rows).execute(sql, parameters)

    def executemany(self, sql: str, parameters: Any, /) -> sqlite3.Cursor:
        with self.lock:
            return super().executemany(sql, parameters)


class Database:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._connection: sqlite3.Connection | None = None
        self._lock = threading.RLock()
        self._depth = 0  # nested transaction() calls of the thread holding the lock

    def open(self) -> None:
        ensure_private_directory(self.path.parent)
        connection = sqlite3.connect(self.path, check_same_thread=False, factory=_SharedConnection)
        connection.lock = self._lock
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("PRAGMA busy_timeout = 5000")
        self._connection = connection
        try:
            ensure_private_file(self.path)
            self._migrate()
        except Exception:
            self.close()
            raise

    def close(self) -> None:
        with self._lock:  # never under a statement of a background thread
            if self._connection is not None:
                self._connection.close()
                self._connection = None

    @property
    def connection(self) -> sqlite3.Connection:
        if self._connection is None:
            raise RuntimeError("Database is not open")
        return self._connection

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            connection = self.connection
            if self._depth:  # part of the outer transaction, which commits or rolls back
                yield connection
                return
            connection.execute("BEGIN IMMEDIATE")
            self._depth = 1
            try:
                yield connection
                connection.commit()
            except Exception:
                connection.rollback()
                raise
            finally:
                self._depth = 0

    def ping(self) -> bool:
        return self.connection.execute("SELECT 1").fetchone()[0] == 1

    def schema_version(self) -> int:
        row = self.connection.execute("SELECT MAX(version) FROM schema_migrations").fetchone()
        return int(row[0] or 0)

    def _migrate(self) -> None:
        self.connection.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        with self.transaction() as connection:
            applied = {
                row[0] for row in connection.execute("SELECT version FROM schema_migrations")
            }
            if applied and max(applied) > MIGRATIONS[-1][0]:
                raise RuntimeError(
                    "The database comes from a newer AidoVox version. Run that version again "
                    "or restore a backup made with this one."
                )
            for version, sql in MIGRATIONS:
                if version in applied:
                    continue
                # executescript implicitly commits, including DDL before a later failure.
                # complete_statement keeps trigger bodies intact in the enclosing transaction.
                statement = ""
                for line in sql.splitlines(keepends=True):
                    statement += line
                    if sqlite3.complete_statement(statement):
                        connection.execute(statement)
                        statement = ""
                if statement.strip():
                    raise ValueError("Incomplete migration SQL")
                connection.execute("INSERT INTO schema_migrations(version) VALUES (?)", (version,))
