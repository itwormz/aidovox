from __future__ import annotations

import os
import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from ..storage.database import Database
from ..storage.filesystem import ensure_private_directory, ensure_private_file
from ..tasks.schema import RetentionArtifact

POLICIES = frozenset({"discard_after_call", "duration", "until_deleted"})


class ArtifactError(ValueError):
    def __init__(self, code: str, status: int = 422):
        super().__init__(code)
        self.code, self.status = code, status


def _timestamp() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class FileRule(BaseModel):
    model_config = ConfigDict(extra="forbid")
    policy: Literal["duration", "until_deleted", "discard_after_call"] = "duration"
    days: int = Field(default=7, ge=1, le=3650)

    def effective(self, audio: bool = False) -> RetentionArtifact:
        return RetentionArtifact(
            policy=self.policy,
            ttl=f"P{self.days}D" if self.policy == "duration" else None,
            capture=audio and self.policy != "discard_after_call",
            content="full" if audio else "redacted",
            consent_policy="confirmed_before_call" if audio else None,
        )


class FilePreferences(BaseModel):
    model_config = ConfigDict(extra="forbid")
    audio: FileRule = Field(default_factory=FileRule)
    transcript: FileRule = Field(default_factory=FileRule)


class ArtifactManager:
    """File artifacts with per-item retention: discard, duration TTL or until_deleted."""

    def __init__(
        self,
        database: Database,
        artifact_dir: Path,
        clock: Callable[[], float] = time.time,
    ):
        self.db = database
        self.artifact_dir = artifact_dir
        self.clock = clock

    def preferences(self, account_id: str) -> FilePreferences:
        row = self.db.connection.execute(
            "SELECT settings FROM file_preferences WHERE account_id=?", (account_id,)
        ).fetchone()
        return FilePreferences.model_validate_json(row["settings"]) if row else FilePreferences()

    def save_preferences(self, account_id: str, preferences: FilePreferences) -> None:
        with self.db.transaction() as con:
            con.execute(
                "INSERT OR REPLACE INTO file_preferences(account_id,settings) VALUES (?,?)",
                (account_id, preferences.model_dump_json()),
            )
            if preferences.audio.policy == "discard_after_call":
                con.execute(
                    "UPDATE preflight_snapshots SET recording_consent=0 WHERE "
                    "account_id=? AND json_extract(snapshot,'$.retention.mode')='inherit'",
                    (account_id,),
                )

    def store(
        self,
        account_id: str,
        kind: str,
        data: bytes,
        policy: str,
        ttl_seconds: float | None = None,
        content: str = "full",
        *,
        session_id: str | None = None,
        task_id: str | None = None,
        revision_id: str | None = None,
    ) -> str | None:
        if policy not in POLICIES:
            raise ArtifactError("invalid_retention_policy")
        if policy == "discard_after_call":
            return None
        if policy == "duration" and not ttl_seconds:
            raise ArtifactError("retention_ttl_required")
        artifact_id = uuid.uuid4().hex
        now = self.clock()
        expires_at = now + ttl_seconds if policy == "duration" else None
        relative = f"artifacts/{account_id}/{artifact_id}"
        path = self.artifact_dir / relative
        ensure_private_directory(path.parent)
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(descriptor, "wb", closefd=False) as stream:
                stream.write(data)
        finally:
            os.close(descriptor)
        ensure_private_file(path)
        with self.db.transaction() as connection:
            connection.execute(
                "INSERT INTO artifacts"
                "(id, account_id, kind, policy, content, relative_path, size, created_at, "
                "expires_at, session_id, task_id, revision_id) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    artifact_id,
                    account_id,
                    kind,
                    policy,
                    content,
                    relative,
                    len(data),
                    now,
                    expires_at,
                    session_id,
                    task_id,
                    revision_id,
                ),
            )
        return artifact_id

    def read(self, account_id: str, artifact_id: str, *, kind: str | None = None) -> bytes:
        return self.readable_path(account_id, artifact_id, kind=kind).read_bytes()

    def readable_path(self, account_id: str, artifact_id: str, *, kind: str | None = None) -> Path:
        row = self._row(account_id, artifact_id)
        if row is None or (kind is not None and row["kind"] != kind):
            raise ArtifactError("artifact_not_found", 404)
        if row["expires_at"] is not None and row["expires_at"] <= self.clock():
            raise ArtifactError("artifact_expired", 410)
        path = self.artifact_dir / row["relative_path"]
        if not path.is_file():
            raise ArtifactError("artifact_not_found", 404)
        return path

    def delete(self, account_id: str, artifact_id: str) -> None:
        row = self._row(account_id, artifact_id)
        if row is None:
            raise ArtifactError("artifact_not_found", 404)
        self._remove(row)

    def list(self, account_id: str) -> list[dict[str, object]]:
        rows = self.db.connection.execute(
            "SELECT id, kind, policy, content, size, created_at, expires_at, "
            "session_id, task_id FROM artifacts "
            "WHERE account_id = ? ORDER BY created_at",
            (account_id,),
        ).fetchall()
        return [dict(row) for row in rows]

    def sweep_expired(self) -> int:
        now = self.clock()
        rows = self.db.connection.execute(
            "SELECT * FROM artifacts WHERE expires_at IS NOT NULL AND expires_at <= ?", (now,)
        ).fetchall()
        for row in rows:
            self._remove(row)
        return len(rows)

    def _remove(self, row) -> None:
        with self.db.transaction() as connection:
            connection.execute("DELETE FROM artifacts WHERE id = ?", (row["id"],))
            key = row["session_id"] or row["id"]
            # The name a call was given goes with its last file.
            connection.execute(
                "DELETE FROM call_titles WHERE account_id = ? AND call_key = ? AND NOT EXISTS "
                "(SELECT 1 FROM artifacts WHERE account_id = ? AND session_id = ?)",
                (row["account_id"], key, row["account_id"], key),
            )
        path = self.artifact_dir / row["relative_path"]
        if path.is_file():
            path.unlink()

    def _row(self, account_id: str, artifact_id: str):
        return self.db.connection.execute(
            "SELECT * FROM artifacts WHERE account_id = ? AND id = ?",
            (account_id, artifact_id),
        ).fetchone()
