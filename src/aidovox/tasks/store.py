from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from aidovox.auth import timestamp, utc_now
from aidovox.storage.database import Database

from .policy import (
    CONTEXT_FIELD_REF,
    PARTICIPANT_FIELD_REF,
    PARTICIPANT_GROUP_REF,
    BrokenReferenceError,
    PolicyResolver,
    PolicySnapshot,
    ResolvedDisclosure,
)
from .schema import TaskDocument, ValidationIssue


class TaskStoreError(ValueError):
    """Base class for deterministic task-store failures."""


class TaskNotFoundError(TaskStoreError):
    """The task is absent from the authenticated account."""


class TaskConflictError(TaskStoreError):
    """The task changed after the client loaded it."""


class TaskValidationError(TaskStoreError):
    def __init__(self, issues: tuple[ValidationIssue, ...]) -> None:
        super().__init__("Task is not ready for preflight")
        self.issues = issues


@dataclass(frozen=True, slots=True)
class TaskRevision:
    id: str
    task_id: str
    account_id: str
    revision: int
    content_hash: str
    document: TaskDocument
    created_at: str
    effective_disclosures: tuple[ResolvedDisclosure, ...] | None


@dataclass(frozen=True, slots=True)
class TaskRecord:
    id: str
    account_id: str
    title: str
    status: str
    current_revision: int
    revision: TaskRevision
    created_at: str
    updated_at: str


class TaskStore:
    def __init__(self, database: Database, policy: PolicyResolver) -> None:
        self.database = database
        self.policy = policy

    def _effective_disclosures(
        self, account_id: str, revision_id: str, document: TaskDocument
    ) -> str | None:
        # Historical metadata at save time; preflight still resolves the current catalog.
        try:
            snapshot = self.policy.build_snapshot(account_id, revision_id, document)
        except BrokenReferenceError:
            return None  # A broken draft is saveable, but its composition is unresolved.
        return json.dumps([item.model_dump(mode="json") for item in snapshot.disclosures])

    def create(self, account_id: str, document: TaskDocument) -> TaskRecord:
        task_id = str(uuid.uuid4())
        revision_id = str(uuid.uuid4())
        serialized = _serialize(document)
        now = timestamp()
        with self.database.transaction() as connection:
            connection.execute(
                """
                INSERT INTO call_tasks(
                    id, account_id, title, status, current_revision, created_at, updated_at
                ) VALUES (?, ?, ?, 'draft', 1, ?, ?)
                """,
                (task_id, account_id, document.metadata.title, now, now),
            )
            connection.execute(
                """
                INSERT INTO task_revisions(
                    id, task_id, account_id, revision, document, content_hash, created_at,
                    effective_disclosures
                ) VALUES (?, ?, ?, 1, ?, ?, ?, ?)
                """,
                (
                    revision_id,
                    task_id,
                    account_id,
                    serialized,
                    _content_hash(serialized),
                    now,
                    self._effective_disclosures(account_id, revision_id, document),
                ),
            )
        return self.get(account_id, task_id)

    def get(self, account_id: str, task_id: str) -> TaskRecord:
        row = self.database.connection.execute(
            """
            SELECT t.id, t.account_id, t.title, t.status, t.current_revision,
                   t.created_at, t.updated_at,
                   r.id AS revision_id, r.document, r.content_hash, r.effective_disclosures,
                   r.created_at AS revision_created_at
            FROM call_tasks t
            JOIN task_revisions r
              ON r.task_id = t.id AND r.revision = t.current_revision
            WHERE t.id = ? AND t.account_id = ?
            """,
            (task_id, account_id),
        ).fetchone()
        if row is None:
            raise TaskNotFoundError("Task not found")
        revision = TaskRevision(
            id=row["revision_id"],
            task_id=row["id"],
            account_id=row["account_id"],
            revision=row["current_revision"],
            content_hash=row["content_hash"],
            document=TaskDocument.model_validate_json(row["document"]),
            created_at=row["revision_created_at"],
            effective_disclosures=tuple(
                ResolvedDisclosure.model_validate(item)
                for item in json.loads(row["effective_disclosures"])
            )
            if row["effective_disclosures"] is not None
            else None,
        )
        return TaskRecord(
            id=row["id"],
            account_id=row["account_id"],
            title=row["title"],
            status=row["status"],
            current_revision=row["current_revision"],
            revision=revision,
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def save_revision(
        self,
        account_id: str,
        task_id: str,
        document: TaskDocument,
        *,
        expected_revision: int,
    ) -> TaskRecord:
        current = self.get(account_id, task_id)
        if current.current_revision != expected_revision:
            raise TaskConflictError("Task was changed by another request")
        next_revision = expected_revision + 1
        revision_id = str(uuid.uuid4())
        serialized = _serialize(document)
        now = timestamp()
        with self.database.transaction() as connection:
            cursor = connection.execute(
                """
                UPDATE call_tasks
                SET title = ?, status = 'validating', current_revision = ?, updated_at = ?
                WHERE id = ? AND account_id = ? AND current_revision = ?
                """,
                (
                    document.metadata.title,
                    next_revision,
                    now,
                    task_id,
                    account_id,
                    expected_revision,
                ),
            )
            if cursor.rowcount == 0:
                raise TaskConflictError("Task was changed by another request")
            connection.execute(
                """
                INSERT INTO task_revisions(
                    id, task_id, account_id, revision, document, content_hash, created_at,
                    effective_disclosures
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    revision_id,
                    task_id,
                    account_id,
                    next_revision,
                    serialized,
                    _content_hash(serialized),
                    now,
                    self._effective_disclosures(account_id, revision_id, document),
                ),
            )
            connection.execute(
                """
                UPDATE preflight_snapshots SET invalidated_at = ?
                WHERE task_id = ? AND account_id = ? AND invalidated_at IS NULL
                """,
                (now, task_id, account_id),
            )
        return self.get(account_id, task_id)

    def invalidate_preflights(self, account_id: str) -> int:
        """Invalidate all fresh preflight snapshots for an account.

        Conservative: a profile activation may change voice behavior for any task,
        so no unstarted task may keep a preflight created before the change.
        """
        now = timestamp()
        with self.database.transaction() as connection:
            cursor = connection.execute(
                "UPDATE preflight_snapshots SET invalidated_at = ? "
                "WHERE account_id = ? AND invalidated_at IS NULL",
                (now, account_id),
            )
            return cursor.rowcount

    def validation_issues(
        self, account_id: str, task_id: str, *, for_execution: bool
    ) -> tuple[ValidationIssue, ...]:
        task = self.get(account_id, task_id)
        issues = list(task.revision.document.semantic_issues(for_execution=for_execution))
        try:
            snapshot = self.policy.build_snapshot(
                account_id, task.revision.id, task.revision.document
            )
            issues.extend(
                self._reference_issues(account_id, task.revision.document, snapshot=snapshot)
            )
            issues.extend(self._field_freshness_issues(snapshot))
        except BrokenReferenceError as error:
            issues.extend(self._reference_issues(account_id, task.revision.document, snapshot=None))
            issues.append(
                ValidationIssue(
                    code="broken_reference",
                    path="disclosure",
                    message=str(error),
                )
            )
        return tuple(issues)

    def _reference_issues(
        self,
        account_id: str,
        document: TaskDocument,
        *,
        snapshot: PolicySnapshot | None,
    ) -> tuple[ValidationIssue, ...]:
        issues = []
        seen: set[str] = set()
        for index, entry in enumerate(document.verification.fields):
            path = f"verification.fields.{index}.ref"
            if entry.ref in seen:
                issues.append(
                    ValidationIssue(
                        code="duplicate_verification_ref",
                        path=path,
                        message="A verification reference may appear only once",
                    )
                )
                continue
            seen.add(entry.ref)
            context = CONTEXT_FIELD_REF.fullmatch(entry.ref)
            participant = PARTICIPANT_FIELD_REF.fullmatch(entry.ref)
            if context:
                exists = context.group(1) in document.context.facts
            elif entry.ref.startswith("output."):
                exists = entry.ref.removeprefix("output.") in document.output.fields
            elif participant and not PARTICIPANT_GROUP_REF.fullmatch(entry.ref):
                role, key = participant.groups()
                person_id = getattr(document.participants, role).person_profile_id
                exists = (
                    self.database.connection.execute(
                        "SELECT 1 FROM identity_fields "
                        "WHERE account_id = ? AND person_id = ? AND reference_key = ?",
                        (account_id, person_id, key),
                    ).fetchone()
                    is not None
                )
            else:
                issues.append(
                    ValidationIssue(
                        code="unsupported_verification_ref",
                        path=path,
                        message="Choose a context, output, or individual participant field",
                    )
                )
                continue
            if not exists:
                issues.append(
                    ValidationIssue(
                        code="broken_reference",
                        path=path,
                        message="Verification field is missing from the task or participant",
                    )
                )
        if document.written_followup.mode == "disabled":
            return tuple(issues)
        for index, channel in enumerate(document.written_followup.channels):
            path = f"written_followup.channels.{index}.recipient_ref"
            ref = channel.recipient_ref
            context = CONTEXT_FIELD_REF.fullmatch(ref)
            participant = PARTICIPANT_FIELD_REF.fullmatch(ref)
            valid = False
            if context:
                key = context.group(1)
                if key not in document.context.facts:
                    issues.append(
                        ValidationIssue(
                            code="broken_reference",
                            path=path,
                            message="Follow-up context fact is missing",
                        )
                    )
                elif (
                    not isinstance(document.context.facts[key], str)
                    or not document.context.facts[key].strip()
                ):
                    issues.append(
                        ValidationIssue(
                            code="followup_recipient_not_text",
                            path=path,
                            message="Follow-up context recipient must be non-empty text",
                        )
                    )
                else:
                    valid = True
            elif participant and not PARTICIPANT_GROUP_REF.fullmatch(ref):
                role, key = participant.groups()
                person_id = getattr(document.participants, role).person_profile_id
                field = self.database.connection.execute(
                    "SELECT field_type FROM identity_fields "
                    "WHERE account_id = ? AND person_id = ? AND reference_key = ?",
                    (account_id, person_id, key),
                ).fetchone()
                if field is None:
                    issues.append(
                        ValidationIssue(
                            code="broken_reference",
                            path=path,
                            message=(
                                "Follow-up recipient is missing from the configured participant"
                            ),
                        )
                    )
                elif field["field_type"] != "email":
                    issues.append(
                        ValidationIssue(
                            code="followup_recipient_not_email",
                            path=path,
                            message="Follow-up participant recipient must be an email field",
                        )
                    )
                else:
                    valid = True
            else:
                issues.append(
                    ValidationIssue(
                        code="unsupported_followup_recipient_ref",
                        path=path,
                        message="Choose a context fact or individual participant email field",
                    )
                )
            if valid and snapshot is not None:
                disclosure = snapshot.disclosure_for(ref)
                if disclosure is None or disclosure.mode == "forbidden":
                    issues.append(
                        ValidationIssue(
                            code="followup_recipient_not_disclosed",
                            path=path,
                            message="Follow-up recipient must be allowed by disclosure policy",
                        )
                    )
        return tuple(issues)

    def _field_freshness_issues(self, snapshot: PolicySnapshot) -> tuple[ValidationIssue, ...]:
        issues = []
        now = utc_now()
        for disclosure in snapshot.disclosures:
            if disclosure.field_id is None or disclosure.mode == "forbidden":
                continue
            field = self.database.connection.execute(
                "SELECT label, expires_at, confirmed_at FROM identity_fields "
                "WHERE id = ? AND account_id = ?",
                (disclosure.field_id, snapshot.account_id),
            ).fetchone()
            if field is None:
                issues.append(
                    ValidationIssue(
                        code="broken_reference",
                        path=f"disclosure.{disclosure.ref}",
                        message=f"Field is missing: {disclosure.label}",
                    )
                )
                continue
            expiry = datetime.fromisoformat(field["expires_at"]) if field["expires_at"] else None
            if expiry is not None and expiry.tzinfo is None:
                expiry = expiry.replace(tzinfo=UTC)
            code = (
                "field_expired"
                if expiry is not None and expiry <= now
                else ("field_review_due" if field["confirmed_at"] is None else None)
            )
            if code:
                issues.append(
                    ValidationIssue(
                        code=code,
                        path=f"disclosure.{disclosure.ref}",
                        message=f"{field['label']}: {code}",
                    )
                )
        return tuple(issues)

    def create_preflight(self, account_id: str, task_id: str) -> PolicySnapshot:
        task = self.get(account_id, task_id)
        issues = self.validation_issues(account_id, task_id, for_execution=True)
        if issues:
            raise TaskValidationError(issues)
        snapshot = self.policy.build_snapshot(account_id, task.revision.id, task.revision.document)
        now = timestamp()
        with self.database.transaction() as connection:
            connection.execute(
                """
                UPDATE preflight_snapshots SET invalidated_at = ?
                WHERE task_id = ? AND account_id = ? AND invalidated_at IS NULL
                """,
                (now, task_id, account_id),
            )
            connection.execute(
                """
                INSERT INTO preflight_snapshots(
                    id, task_id, revision_id, account_id, snapshot, created_at, invalidated_at
                ) VALUES (?, ?, ?, ?, ?, ?, NULL)
                """,
                (
                    snapshot.id,
                    task_id,
                    task.revision.id,
                    account_id,
                    snapshot.model_dump_json(),
                    now,
                ),
            )
            connection.executemany(
                """
                INSERT INTO preflight_dependencies(
                    snapshot_id, account_id, object_type, object_id, object_version
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (
                    (
                        snapshot.id,
                        account_id,
                        dependency.object_type,
                        dependency.object_id,
                        dependency.object_version,
                    )
                    for dependency in snapshot.dependencies
                ),
            )
            connection.execute(
                "UPDATE call_tasks SET status = 'ready', updated_at = ? WHERE id = ?",
                (now, task_id),
            )
        return snapshot

    def get_fresh_preflight(self, account_id: str, snapshot_id: str) -> PolicySnapshot:
        row = self.database.connection.execute(
            """
            SELECT p.snapshot, p.invalidated_at, p.revision_id, t.current_revision,
                   r.revision
            FROM preflight_snapshots p
            JOIN call_tasks t ON t.id = p.task_id AND t.account_id = p.account_id
            JOIN task_revisions r ON r.id = p.revision_id
            WHERE p.id = ? AND p.account_id = ?
            """,
            (snapshot_id, account_id),
        ).fetchone()
        if row is None:
            raise TaskNotFoundError("Preflight snapshot not found")
        if row["invalidated_at"] is not None or row["current_revision"] != row["revision"]:
            raise TaskConflictError("Preflight snapshot is stale")
        snapshot = PolicySnapshot.model_validate_json(row["snapshot"])
        issues = self._field_freshness_issues(snapshot)
        if issues:
            raise TaskValidationError(issues)
        return snapshot

    def fresh_confirmed_preflight(self, account_id: str, task_id: str) -> PolicySnapshot | None:
        """Return a fresh, already-confirmed preflight for the current revision, if any.

        The scheduler reuses it so an autonomous `builtin_llm` attempt never bypasses
        the human review: no confirmed snapshot means no auto-start.
        """
        task = self.get(account_id, task_id)
        row = self.database.connection.execute(
            "SELECT id FROM preflight_snapshots WHERE account_id = ? AND task_id = ? "
            "AND revision_id = ? AND invalidated_at IS NULL AND confirmed_at IS NOT NULL "
            "ORDER BY created_at DESC LIMIT 1",
            (account_id, task_id, task.revision.id),
        ).fetchone()
        if row is None:
            return None
        return self.get_fresh_preflight(account_id, row["id"])

    def confirm_preflight(self, account_id: str, snapshot_id: str) -> None:
        self.get_fresh_preflight(account_id, snapshot_id)
        with self.database.transaction() as connection:
            connection.execute(
                "UPDATE preflight_snapshots SET confirmed_at = ? WHERE id = ? AND account_id = ?",
                (timestamp(), snapshot_id, account_id),
            )


def _serialize(document: TaskDocument) -> str:
    return json.dumps(
        document.model_dump(mode="json"),
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    )


def _content_hash(serialized: str) -> str:
    return hashlib.sha256(serialized.encode()).hexdigest()
