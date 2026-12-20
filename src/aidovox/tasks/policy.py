from __future__ import annotations

import re
import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict

from aidovox.auth import timestamp
from aidovox.identity.vault import IdentityField, IdentityVault, VaultNotFoundError

from .schema import DisclosureMode, TaskDocument

PARTICIPANT_GROUP_REF = re.compile(
    r"^participants\.(caller|represented_party)\.data_groups\.([a-z][a-z0-9._-]*)$"
)
PARTICIPANT_FIELD_REF = re.compile(
    r"^participants\.(caller|represented_party)\.([a-z][a-z0-9._-]*)$"
)
CONTEXT_FIELD_REF = re.compile(r"^context\.facts\.([A-Za-z][A-Za-z0-9_-]*)$")
MODE_RANK: dict[DisclosureMode, int] = {
    "allowed": 0,
    "requires_approval": 1,
    "forbidden": 2,
}


class PolicyError(ValueError):
    """Base class for deterministic task-policy failures."""


class BrokenReferenceError(PolicyError):
    """A task refers to a missing or mismatched vault object."""


class PolicyDeniedError(PolicyError):
    """A field or action is outside the immutable task policy."""


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class SnapshotDependency(StrictModel):
    object_type: Literal["person", "field", "group"]
    object_id: str
    object_version: int


class ResolvedParticipant(StrictModel):
    role: Literal["caller", "represented_party"]
    person_id: str
    kind: Literal["owner", "represented"]
    display_name: str
    version: int


class ResolvedDisclosure(StrictModel):
    ref: str
    label: str
    mode: DisclosureMode
    source: Literal["field", "group", "context"]
    person_id: str | None = None
    field_id: str | None = None
    field_version: int | None = None


class ResolvedAction(StrictModel):
    action: str
    mode: DisclosureMode


class PolicySnapshot(StrictModel):
    id: str
    task_revision_id: str
    account_id: str
    created_at: str
    participants: tuple[ResolvedParticipant, ...]
    disclosures: tuple[ResolvedDisclosure, ...]
    actions: tuple[ResolvedAction, ...]
    dependencies: tuple[SnapshotDependency, ...]
    context_values: dict[str, str | int | float | bool | None]
    monetary_limit: dict[str, object]
    safety_limits: dict[str, object]
    retention: dict[str, object]
    dialogue_boundary: Literal["builtin_llm", "external_agent", "none"]

    def disclosure_for(self, ref: str) -> ResolvedDisclosure | None:
        return next((item for item in self.disclosures if item.ref == ref), None)

    def context_value(self, ref: str) -> str | None:
        value = self.context_values.get(ref)
        return None if value is None else str(value)

    def action_mode(self, action: str) -> DisclosureMode:
        resolved = next((item for item in self.actions if item.action == action), None)
        return resolved.mode if resolved else "forbidden"


class FieldToken(StrictModel):
    snapshot_id: str
    ref: str


class PolicyResolver:
    def __init__(self, vault: IdentityVault) -> None:
        self.vault = vault

    def build_snapshot(
        self, account_id: str, task_revision_id: str, task: TaskDocument
    ) -> PolicySnapshot:
        participants = self._resolve_participants(account_id, task)
        by_role = {participant.role: participant for participant in participants}
        dependencies: dict[tuple[str, str], SnapshotDependency] = {
            ("person", participant.person_id): SnapshotDependency(
                object_type="person",
                object_id=participant.person_id,
                object_version=participant.version,
            )
            for participant in participants
        }
        resolved: dict[str, ResolvedDisclosure] = {}

        for entry in task.disclosure.groups:
            match = PARTICIPANT_GROUP_REF.fullmatch(entry.ref)
            if not match:
                raise BrokenReferenceError(f"Unsupported group reference: {entry.ref}")
            role, reference_key = match.groups()
            participant = by_role.get(role)
            if participant is None:
                raise BrokenReferenceError(f"Participant is not configured: {role}")
            try:
                group = self.vault.get_group_by_reference(
                    account_id, participant.person_id, reference_key
                )
            except VaultNotFoundError as error:
                raise BrokenReferenceError(str(error)) from error
            dependencies[("group", group.id)] = SnapshotDependency(
                object_type="group", object_id=group.id, object_version=group.version
            )
            if group.missing_fields:
                raise BrokenReferenceError(
                    f"Deleted fields in group {entry.ref}: "
                    + ", ".join(group.missing_fields.values())
                )
            if not group.field_ids:
                raise BrokenReferenceError(f"Data group is empty: {entry.ref}")
            for field_id in group.field_ids:
                identity_field = self.vault.get_field(account_id, field_id)
                dependencies[("field", identity_field.id)] = _field_dependency(identity_field)
                ref = f"participants.{role}.{identity_field.reference_key}"
                candidate = _resolved_identity_field(ref, identity_field, entry.mode, "group")
                current = resolved.get(ref)
                if current is None or MODE_RANK[candidate.mode] > MODE_RANK[current.mode]:
                    resolved[ref] = candidate

        for entry in task.disclosure.fields:
            participant_match = PARTICIPANT_FIELD_REF.fullmatch(entry.ref)
            context_match = CONTEXT_FIELD_REF.fullmatch(entry.ref)
            if participant_match:
                role, reference_key = participant_match.groups()
                participant = by_role.get(role)
                if participant is None:
                    raise BrokenReferenceError(f"Participant is not configured: {role}")
                try:
                    identity_field = self.vault.get_field_by_reference(
                        account_id, participant.person_id, reference_key
                    )
                except VaultNotFoundError as error:
                    raise BrokenReferenceError(str(error)) from error
                dependencies[("field", identity_field.id)] = _field_dependency(identity_field)
                resolved[entry.ref] = _resolved_identity_field(
                    entry.ref, identity_field, entry.mode, "field"
                )
            elif context_match:
                fact_key = context_match.group(1)
                if fact_key not in task.context.facts:
                    raise BrokenReferenceError(f"Context fact is missing: {entry.ref}")
                resolved[entry.ref] = ResolvedDisclosure(
                    ref=entry.ref,
                    label=fact_key.replace("_", " ").title(),
                    mode=entry.mode,
                    source="context",
                )
            else:
                raise BrokenReferenceError(f"Unsupported field reference: {entry.ref}")

        # Result references track library changes without granting disclosure or loading values.
        result_refs = [entry.ref for entry in task.verification.fields]
        if task.written_followup.mode != "disabled":
            result_refs.extend(channel.recipient_ref for channel in task.written_followup.channels)
        for ref in result_refs:
            match = PARTICIPANT_FIELD_REF.fullmatch(ref)
            if match is None or PARTICIPANT_GROUP_REF.fullmatch(ref):
                continue
            role, key = match.groups()
            participant = by_role.get(role)
            if participant is None:
                continue
            field = self.vault.database.connection.execute(
                "SELECT id, version FROM identity_fields "
                "WHERE account_id = ? AND person_id = ? AND reference_key = ?",
                (account_id, participant.person_id, key),
            ).fetchone()
            if field is not None:
                dependencies[("field", field["id"])] = SnapshotDependency(
                    object_type="field", object_id=field["id"], object_version=field["version"]
                )

        actions = tuple(
            ResolvedAction(action=action, mode=mode)
            for mode, values in (
                ("allowed", task.authority.allowed_actions),
                ("requires_approval", task.authority.requires_approval),
                ("forbidden", task.authority.forbidden_actions),
            )
            for action in sorted(values)
        )
        return PolicySnapshot(
            id=str(uuid.uuid4()),
            task_revision_id=task_revision_id,
            account_id=account_id,
            created_at=timestamp(),
            participants=participants,
            disclosures=tuple(sorted(resolved.values(), key=lambda item: item.ref)),
            actions=actions,
            dependencies=tuple(
                sorted(
                    dependencies.values(),
                    key=lambda item: (item.object_type, item.object_id),
                )
            ),
            context_values={
                disclosure.ref: task.context.facts[
                    CONTEXT_FIELD_REF.fullmatch(disclosure.ref).group(1)
                ]
                for disclosure in resolved.values()
                if disclosure.source == "context"
            },
            monetary_limit=task.authority.monetary_limit.model_dump(mode="json"),
            safety_limits={
                "max_call_duration_seconds": task.safety.max_call_duration_seconds,
                "max_call_cost": task.safety.max_call_cost.model_dump(mode="json"),
                "max_task_total_cost": task.safety.max_task_total_cost.model_dump(mode="json"),
            },
            retention=task.retention.model_dump(mode="json"),
            dialogue_boundary=task.runtime.dialogue_driver,
        )

    @staticmethod
    def issue_field_token(snapshot: PolicySnapshot, ref: str) -> FieldToken:
        disclosure = snapshot.disclosure_for(ref)
        if disclosure is None or disclosure.mode == "forbidden":
            raise PolicyDeniedError("Field is not permitted by the task policy")
        return FieldToken(snapshot_id=snapshot.id, ref=ref)

    def resolve_field_token(
        self,
        account_id: str,
        snapshot: PolicySnapshot,
        token: FieldToken,
        *,
        approval_granted: bool = False,
    ) -> str:
        if snapshot.account_id != account_id or token.snapshot_id != snapshot.id:
            raise PolicyDeniedError("Field token does not belong to this policy snapshot")
        disclosure = snapshot.disclosure_for(token.ref)
        if disclosure is None or disclosure.mode == "forbidden":
            raise PolicyDeniedError("Field is not permitted by the task policy")
        if disclosure.mode == "requires_approval" and not approval_granted:
            raise PolicyDeniedError("Field requires explicit approval")
        if disclosure.source == "context":
            value = snapshot.context_value(disclosure.ref)
            if value is None:
                raise BrokenReferenceError("Context fact is no longer available")
            return value
        if disclosure.field_id is None or disclosure.field_version is None:
            raise BrokenReferenceError("Identity field metadata is incomplete")
        identity_field = self.vault.get_field(account_id, disclosure.field_id)
        if identity_field.version != disclosure.field_version:
            raise BrokenReferenceError("Identity field changed after preflight")
        return identity_field.value

    @staticmethod
    def require_action(
        snapshot: PolicySnapshot, action: str, *, approval_granted: bool = False
    ) -> None:
        mode = snapshot.action_mode(action)
        if mode == "forbidden":
            raise PolicyDeniedError("Action is not permitted by the task policy")
        if mode == "requires_approval" and not approval_granted:
            raise PolicyDeniedError("Action requires explicit approval")

    def _resolve_participants(
        self, account_id: str, task: TaskDocument
    ) -> tuple[ResolvedParticipant, ...]:
        try:
            caller = self.vault.get_person(account_id, task.participants.caller.person_profile_id)
        except VaultNotFoundError as error:
            raise BrokenReferenceError(str(error)) from error
        if caller.kind != "owner":
            raise BrokenReferenceError("Caller must be the account owner profile")
        resolved = [
            ResolvedParticipant(
                role="caller",
                person_id=caller.id,
                kind="owner",
                display_name=caller.display_name,
                version=caller.version,
            )
        ]
        represented_id = task.participants.represented_party.person_profile_id
        if represented_id:
            try:
                represented = self.vault.get_person(account_id, represented_id)
            except VaultNotFoundError as error:
                raise BrokenReferenceError(str(error)) from error
            if represented.kind != "represented":
                raise BrokenReferenceError("Represented party must use a represented profile")
            resolved.append(
                ResolvedParticipant(
                    role="represented_party",
                    person_id=represented.id,
                    kind="represented",
                    display_name=represented.display_name,
                    version=represented.version,
                )
            )
        return tuple(resolved)


def _resolved_identity_field(
    ref: str,
    identity_field: IdentityField,
    mode: DisclosureMode,
    source: Literal["field", "group"],
) -> ResolvedDisclosure:
    return ResolvedDisclosure(
        ref=ref,
        label=identity_field.label,
        mode=mode,
        source=source,
        person_id=identity_field.person_id,
        field_id=identity_field.id,
        field_version=identity_field.version,
    )


def _field_dependency(identity_field: IdentityField) -> SnapshotDependency:
    return SnapshotDependency(
        object_type="field",
        object_id=identity_field.id,
        object_version=identity_field.version,
    )
