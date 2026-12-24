from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import asdict
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import Field

from aidovox.auth import Principal, timestamp
from aidovox.identity.vault import (
    IdentityVault,
    VaultConflictError,
    VaultError,
    validate_field_value,
)
from aidovox.web.api import Body, access


class PersonCreate(Body):
    display_name: str = Field(min_length=1, max_length=200)


class PersonWrite(PersonCreate):
    expected_version: int = Field(ge=1)


class Membership(Body):
    version: int = Field(ge=1)
    included: bool


class FieldCreate(Body):
    person_id: str
    field_type: str
    label: str = Field(min_length=1, max_length=200)
    value: str = Field(min_length=1, max_length=8000)
    expires_at: str | None = None
    confirmed: bool = False
    memberships: dict[str, Membership] = Field(default_factory=dict)


class FieldWrite(Body):
    expected_version: int = Field(ge=1)
    label: str = Field(min_length=1, max_length=200)
    value: str | None = Field(default=None, min_length=1, max_length=8000)
    expires_at: str | None = None
    confirmed: bool | None = None
    memberships: dict[str, Membership] = Field(default_factory=dict)


class GroupCreate(Body):
    person_id: str
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    search_tags: tuple[str, ...] = ()
    field_ids: tuple[str, ...] = ()


class GroupWrite(GroupCreate):
    person_id: str | None = None
    expected_version: int = Field(ge=1)


class CardField(Body):
    """A new or changed value; `key` names it in the reply and in the card's sets."""

    key: str = Field(min_length=1, max_length=80)
    id: str | None = None
    version: int = Field(default=1, ge=1)
    field_type: str | None = None
    label: str = Field(min_length=1, max_length=200)
    value: str = Field(min_length=1, max_length=8000)
    expires_at: str | None = None


class CardGroup(Body):
    key: str | None = Field(default=None, max_length=80)  # names a new section in `group_order`
    id: str | None = None
    version: int = Field(default=1, ge=1)
    name: str = Field(min_length=1, max_length=200)
    fields: tuple[str, ...] = ()  # keys of this card's fields or ids of saved ones
    missing: tuple[str, ...] = ()  # deleted fields the section still remembers


class Removed(Body):
    id: str
    version: int = Field(ge=1)


class PersonCard(Body):
    """Only what the user changed; everything is saved together or not at all."""

    expected_version: int = Field(ge=1)
    display_name: str = Field(min_length=1, max_length=200)
    fields: tuple[CardField, ...] = Field(default=(), max_length=500)
    groups: tuple[CardGroup, ...] = Field(default=(), max_length=200)
    # Ids of all sections, or keys of the new ones, when their order changed.
    # A person may have more sections than one save can change.
    group_order: tuple[str, ...] = Field(default=(), max_length=5000)
    removed_fields: tuple[Removed, ...] = Field(default=(), max_length=500)
    removed_groups: tuple[Removed, ...] = Field(default=(), max_length=200)


class Delete(Body):
    expected_version: int = Field(ge=1)
    confirmation_token: str | None = None


class FieldTypeCreate(Body):
    key: str = Field(min_length=1, max_length=80)
    label_ru: str = Field(min_length=1, max_length=200)
    label_en: str = Field(min_length=1, max_length=200)
    category: Literal["basic", "contacts", "ids", "other"] = "other"
    validator: Literal["text", "phone", "email", "date"] = "text"


class FieldTypeWrite(Body):
    label_ru: str = Field(min_length=1, max_length=200)
    label_en: str = Field(min_length=1, max_length=200)


def metadata(field):
    return {key: value for key, value in asdict(field).items() if key != "value"}


def build_library_router() -> APIRouter:
    router = APIRouter(
        prefix="/api/library", dependencies=[Depends(access("tasks:write", human=True))]
    )

    @router.post("/people", status_code=201)
    async def create_person(
        body: PersonCreate,
        request: Request,
        p: Annotated[Principal, Depends(access("tasks:write", human=True))],
    ):
        return asdict(
            request.app.state.identity_vault.create_represented_person(
                p.account_id, body.display_name
            )
        )

    @router.put("/people/{person_id}")
    async def update_person(
        person_id: str,
        body: PersonWrite,
        request: Request,
        p: Annotated[Principal, Depends(access("tasks:write", human=True))],
    ):
        return asdict(
            request.app.state.identity_vault.update_person(
                p.account_id,
                person_id,
                display_name=body.display_name,
                expected_version=body.expected_version,
            )
        )

    @router.put("/people/{person_id}/card")
    async def save_card(
        person_id: str,
        body: PersonCard,
        request: Request,
        p: Annotated[Principal, Depends(access("tasks:write", human=True))],
    ):
        with request.app.state.database.transaction():
            save_person_card(request.app.state.identity_vault, p, person_id, body)
        return {"saved": True}

    @router.post("/fields", status_code=201)
    async def create_field(
        body: FieldCreate,
        request: Request,
        p: Annotated[Principal, Depends(access("tasks:write", human=True))],
    ):
        field = request.app.state.identity_vault.create_field(
            p.account_id,
            body.person_id,
            reference_key="field_" + uuid.uuid4().hex,
            field_type=body.field_type,
            label=body.label,
            value=body.value,
            expires_at=body.expires_at,
            confirmed_at=timestamp() if body.confirmed else None,
            confirmed_by=p.username if body.confirmed else None,
            memberships={
                key: (value.version, value.included) for key, value in body.memberships.items()
            },
        )
        return metadata(field)

    @router.put("/fields/{field_id}")
    async def update_field(
        field_id: str,
        body: FieldWrite,
        request: Request,
        p: Annotated[Principal, Depends(access("tasks:write", human=True))],
    ):
        vault = request.app.state.identity_vault
        current = vault.get_field(p.account_id, field_id)
        confirmed_at = timestamp() if body.confirmed else None
        confirmed_by = p.username if body.confirmed else None
        if body.confirmed is None and body.value is None:
            confirmed_at = current.confirmed_at
            confirmed_by = current.confirmed_by
        return metadata(
            vault.update_field(
                p.account_id,
                field_id,
                label=body.label,
                value=current.value if body.value is None else body.value,
                expires_at=body.expires_at,
                confirmed_at=confirmed_at,
                confirmed_by=confirmed_by,
                expected_version=body.expected_version,
                memberships={
                    key: (value.version, value.included) for key, value in body.memberships.items()
                },
            )
        )

    @router.post("/fields/{field_id}/reveal")
    async def reveal(
        field_id: str,
        request: Request,
        p: Annotated[Principal, Depends(access("tasks:write", human=True))],
    ):
        field = request.app.state.identity_vault.get_field(p.account_id, field_id)
        return {"value": field.value, "version": field.version}

    @router.post("/groups", status_code=201)
    async def create_group(
        body: GroupCreate,
        request: Request,
        p: Annotated[Principal, Depends(access("tasks:write", human=True))],
    ):
        return asdict(
            request.app.state.identity_vault.create_group(
                p.account_id,
                body.person_id,
                reference_key="group_" + uuid.uuid4().hex,
                name=body.name,
                description=body.description,
                search_tags=body.search_tags,
                field_ids=body.field_ids,
            )
        )

    @router.put("/groups/{group_id}")
    async def update_group(
        group_id: str,
        body: GroupWrite,
        request: Request,
        p: Annotated[Principal, Depends(access("tasks:write", human=True))],
    ):
        vault = request.app.state.identity_vault
        current = vault.get_group(p.account_id, group_id)
        if body.person_id is not None and current.person_id != body.person_id:
            raise VaultConflictError("Cannot move a group to another person")
        return asdict(
            vault.update_group(
                p.account_id,
                group_id,
                name=body.name,
                description=body.description,
                search_tags=body.search_tags,
                field_ids=body.field_ids,
                expected_version=body.expected_version,
            )
        )

    @router.get("/field-types")
    async def list_field_types(
        request: Request,
        p: Annotated[Principal, Depends(access("tasks:write", human=True))],
    ):
        vault = request.app.state.identity_vault
        return [asdict(item) for item in vault.list_field_types(p.account_id)]

    @router.post("/field-types", status_code=201)
    async def create_field_type(
        body: FieldTypeCreate,
        request: Request,
        p: Annotated[Principal, Depends(access("tasks:write", human=True))],
    ):
        return asdict(
            request.app.state.identity_vault.create_field_type(
                p.account_id,
                key=body.key,
                label_ru=body.label_ru,
                label_en=body.label_en,
                category=body.category,
                validator=body.validator,
            )
        )

    @router.put("/field-types/{key}")
    async def update_field_type(
        key: str,
        body: FieldTypeWrite,
        request: Request,
        p: Annotated[Principal, Depends(access("tasks:write", human=True))],
    ):
        return asdict(
            request.app.state.identity_vault.update_field_type(
                p.account_id, key, label_ru=body.label_ru, label_en=body.label_en
            )
        )

    @router.delete("/field-types/{key}", status_code=204)
    async def delete_field_type(
        key: str,
        request: Request,
        p: Annotated[Principal, Depends(access("tasks:write", human=True))],
    ):
        request.app.state.identity_vault.delete_field_type(p.account_id, key)
        return None

    @router.get("/{kind}/{object_id}/usage")
    async def usage(
        kind: Literal["people", "fields", "groups"],
        object_id: str,
        request: Request,
        p: Annotated[Principal, Depends(access("tasks:write", human=True))],
    ):
        return library_usage(request, p.account_id, kind, object_id)

    @router.delete("/{kind}/{object_id}")
    async def delete(
        kind: Literal["people", "fields", "groups"],
        object_id: str,
        body: Delete,
        request: Request,
        p: Annotated[Principal, Depends(access("tasks:write", human=True))],
    ):
        vault = request.app.state.identity_vault
        # Lock before recomputing dependencies: another writer cannot alter the
        # reviewed object, membership or task revision between preview check/delete.
        with request.app.state.database.transaction() as connection:
            preview = library_usage(request, p.account_id, kind, object_id)
            if preview["version"] != body.expected_version:
                raise VaultConflictError("Object changed; review deletion again")
            dependent = any(preview[key] for key in ("groups", "fields", "tasks"))
            if (dependent or body.confirmation_token is not None) and (
                body.confirmation_token != preview["confirmation_token"]
            ):
                raise VaultConflictError("Dependencies changed; review deletion again")
            {
                "people": vault.delete_person,
                "fields": vault.delete_field,
                "groups": vault.delete_group,
            }[kind](p.account_id, object_id, connection=connection)
        return {"deleted": True}

    return router


def save_person_card(vault: IdentityVault, p: Principal, person_id: str, body: PersonCard) -> None:
    account = p.account_id
    person = vault.get_person(account, person_id)
    if person.version != body.expected_version:
        raise VaultConflictError("Person was changed by another request")

    def own(item, saved):
        if saved.person_id != person_id:
            raise VaultError("The record belongs to another person")
        if saved.version != item.version:
            raise VaultConflictError("Record was changed by another request")
        return saved

    wrong = {}
    for item in body.fields:
        kind = (
            own(item, vault.get_field(account, item.id)).field_type if item.id else item.field_type
        )
        validator = vault.field_type_validator(account, kind or "")
        try:
            validate_field_value(validator, item.value)
        except VaultError:
            wrong[item.key] = validator
    if wrong:
        raise HTTPException(422, {"code": "invalid_values", "fields": wrong})

    if body.display_name.strip() != person.display_name:
        vault.update_person(
            account,
            person_id,
            display_name=body.display_name,
            expected_version=body.expected_version,
        )
    ids = {}
    for item in body.fields:
        common = {
            "label": item.label,
            "value": item.value,
            "expires_at": item.expires_at,
            # The user has just looked at these values and saved them.
            "confirmed_at": timestamp(),
            "confirmed_by": p.username,
        }
        if item.id:
            saved = vault.update_field(account, item.id, expected_version=item.version, **common)
        else:
            saved = vault.create_field(
                account,
                person_id,
                reference_key="field_" + uuid.uuid4().hex,
                field_type=item.field_type or "",
                **common,
            )
        ids[item.key] = saved.id
    sections = {}
    for item in body.groups:
        members = tuple(ids.get(key, key) for key in item.fields)
        if item.id:
            saved = own(item, vault.get_group(account, item.id))
            vault.update_group(
                account,
                item.id,
                name=item.name,
                description=saved.description,
                search_tags=saved.search_tags,
                field_ids=members,
                keep_missing=item.missing,
                expected_version=item.version,
            )
        else:
            created = vault.create_group(
                account,
                person_id,
                reference_key="group_" + uuid.uuid4().hex,
                name=item.name,
                field_ids=members,
            )
            if item.key:
                sections[item.key] = created.id
    if body.group_order:
        order = [sections.get(key, key) for key in body.group_order]
        vault.order_groups(account, person_id, order)
    for item in body.removed_groups:
        own(item, vault.get_group(account, item.id))
        vault.delete_group(account, item.id)
    # Last: the sets above no longer list these fields.
    for item in body.removed_fields:
        own(item, vault.get_field(account, item.id))
        vault.delete_field(account, item.id)


def library_usage(request: Request, account_id: str, kind: str, object_id: str):
    vault = request.app.state.identity_vault
    item = {"people": vault.get_person, "fields": vault.get_field, "groups": vault.get_group}[kind](
        account_id, object_id
    )
    person_id = item.id if kind == "people" else item.person_id
    groups = vault.list_groups(account_id, person_id)
    containing = [
        g
        for g in groups
        if kind == "people"
        or (kind == "fields" and object_id in g.field_ids)
        or (kind == "groups" and g.id == object_id)
    ]
    affected = []
    # Current revisions also include drafts that have never had a preflight.
    rows = request.app.state.database.connection.execute(
        "SELECT t.id, t.title, t.current_revision, r.document FROM call_tasks t "
        "JOIN task_revisions r ON r.task_id=t.id AND r.revision=t.current_revision "
        "WHERE t.account_id=? AND r.account_id=? AND t.status != 'archived'",
        (account_id, account_id),
    )
    for row in rows:
        doc = json.loads(row["document"])
        refs = set()

        def collect(value, refs):
            if isinstance(value, dict):
                for key, child in value.items():
                    if key in {"ref", "recipient_ref"} and isinstance(child, str):
                        refs.add(child)
                    else:
                        collect(child, refs)
            elif isinstance(value, list):
                for child in value:
                    collect(child, refs)

        collect(doc, refs)
        used = False
        for role, participant in doc["participants"].items():
            if participant.get("person_profile_id") != person_id:
                continue
            prefix = f"participants.{role}."
            candidates = {prefix + "data_groups." + g.reference_key for g in containing}
            if kind == "fields":
                candidates.add(prefix + item.reference_key)
            used |= kind == "people" or bool(candidates & refs)
        if used:
            affected.append(
                {"id": row["id"], "title": row["title"], "revision": row["current_revision"]}
            )
    preview = {
        "version": item.version,
        "groups": [
            {"id": g.id, "name": g.name, "version": g.version}
            for g in containing
            if kind != "groups"
        ],
        "fields": [
            {"id": f.id, "label": f.label, "version": f.version}
            for f in vault.list_fields(account_id, person_id)
        ]
        if kind == "people"
        else [],
        "tasks": affected,
    }
    preview["confirmation_token"] = hashlib.sha256(
        json.dumps([account_id, kind, object_id, preview], sort_keys=True).encode()
    ).hexdigest()
    return preview
