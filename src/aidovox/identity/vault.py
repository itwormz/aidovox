from __future__ import annotations

import json
import re
import sqlite3
import uuid
from collections.abc import Sequence
from contextlib import nullcontext
from dataclasses import dataclass, field
from datetime import date, datetime

from aidovox.auth import timestamp
from aidovox.storage.database import Database

REFERENCE_KEY = re.compile(r"^[a-z][a-z0-9]*(?:[._-][a-z0-9]+)*$")
E164 = re.compile(r"^\+[1-9][0-9]{7,14}$")
EMAIL = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
# key, Russian label, English label, category, validator
DEFAULT_FIELD_TYPES: tuple[tuple[str, str, str, str, str], ...] = (
    ("first_name", "Имя", "First name", "basic", "text"),
    ("last_name", "Фамилия", "Last name", "basic", "text"),
    ("preferred_name", "Предпочитаемое имя", "Preferred name", "basic", "text"),
    ("date_of_birth", "Дата рождения", "Date of birth", "basic", "date"),
    ("phone", "Телефон", "Phone", "contacts", "phone"),
    ("email", "Email", "Email", "contacts", "email"),
    ("address", "Адрес", "Address", "contacts", "text"),
    ("document_type", "Тип документа", "Document type", "ids", "text"),
    ("document_number", "Номер документа", "Document number", "ids", "text"),
    ("account_identifier", "Клиентский идентификатор", "Account identifier", "ids", "text"),
    ("custom_text", "Произвольный текст", "Custom text", "other", "text"),
)
VALIDATORS = frozenset({"text", "phone", "email", "date"})


class VaultError(ValueError):
    """Base class for deterministic identity-vault failures."""


class VaultNotFoundError(VaultError):
    """The requested object is absent from the authenticated account."""


class VaultConflictError(VaultError):
    """The requested mutation conflicts with the current object version."""


@dataclass(frozen=True, slots=True)
class PersonProfile:
    id: str
    account_id: str
    kind: str
    display_name: str
    version: int


@dataclass(frozen=True, slots=True)
class IdentityField:
    id: str
    account_id: str
    person_id: str
    reference_key: str
    field_type: str
    label: str
    value: str = field(repr=False)
    expires_at: str | None
    confirmed_at: str | None
    version: int
    confirmed_by: str | None = None


@dataclass(frozen=True, slots=True)
class DataGroup:
    id: str
    account_id: str
    person_id: str
    reference_key: str
    name: str
    description: str | None
    search_tags: tuple[str, ...]
    field_ids: tuple[str, ...]
    version: int
    missing_fields: dict[str, str] = field(default_factory=dict)
    created_at: str = ""


@dataclass(frozen=True, slots=True)
class FieldType:
    key: str
    label_ru: str
    label_en: str
    category: str
    validator: str
    builtin: bool


class IdentityVault:
    def __init__(self, database: Database) -> None:
        self.database = database

    def owner(self, account_id: str) -> PersonProfile:
        row = self.database.connection.execute(
            "SELECT * FROM person_profiles WHERE account_id = ? AND kind = 'owner'",
            (account_id,),
        ).fetchone()
        if row is None:
            raise VaultNotFoundError("Owner profile not found")
        return _person(row)

    def get_person(self, account_id: str, person_id: str) -> PersonProfile:
        row = self.database.connection.execute(
            "SELECT * FROM person_profiles WHERE id = ? AND account_id = ?",
            (person_id, account_id),
        ).fetchone()
        if row is None:
            raise VaultNotFoundError("Person profile not found")
        return _person(row)

    def list_people(self, account_id: str) -> tuple[PersonProfile, ...]:
        rows = self.database.connection.execute(
            """
            SELECT * FROM person_profiles
            WHERE account_id = ?
            ORDER BY CASE kind WHEN 'owner' THEN 0 ELSE 1 END, display_name, id
            """,
            (account_id,),
        ).fetchall()
        return tuple(_person(row) for row in rows)

    def create_represented_person(self, account_id: str, display_name: str) -> PersonProfile:
        cleaned = display_name.strip()
        if not cleaned:
            raise VaultError("Display name cannot be blank")
        person_id = str(uuid.uuid4())
        now = timestamp()
        with self.database.transaction() as connection:
            connection.execute(
                """
                INSERT INTO person_profiles(
                    id, account_id, kind, display_name, version, created_at, updated_at
                ) VALUES (?, ?, 'represented', ?, 1, ?, ?)
                """,
                (person_id, account_id, cleaned, now, now),
            )
        return self.get_person(account_id, person_id)

    def update_person(
        self, account_id: str, person_id: str, *, display_name: str, expected_version: int
    ) -> PersonProfile:
        cleaned = display_name.strip()
        if not cleaned:
            raise VaultError("Display name cannot be blank")
        with self.database.transaction() as connection:
            cursor = connection.execute(
                """
                UPDATE person_profiles
                SET display_name = ?, version = version + 1, updated_at = ?
                WHERE id = ? AND account_id = ? AND version = ?
                """,
                (cleaned, timestamp(), person_id, account_id, expected_version),
            )
            if cursor.rowcount == 0:
                self._raise_missing_or_conflict("person_profiles", account_id, person_id)
            self._invalidate(connection, account_id, "person", person_id)
        return self.get_person(account_id, person_id)

    def delete_person(
        self, account_id: str, person_id: str, *, connection: sqlite3.Connection | None = None
    ) -> None:
        person = self.get_person(account_id, person_id)
        if person.kind == "owner":
            raise VaultConflictError("Owner profile cannot be deleted")
        with (
            nullcontext(connection)
            if connection is not None
            else self.database.transaction() as connection
        ):
            self._invalidate(connection, account_id, "person", person_id)
            connection.execute(
                "DELETE FROM person_profiles WHERE id = ? AND account_id = ?",
                (person_id, account_id),
            )

    def _ensure_field_types(self, connection: sqlite3.Connection, account_id: str) -> None:
        now = timestamp()
        for position, (key, ru, en, category, validator) in enumerate(DEFAULT_FIELD_TYPES):
            connection.execute(
                """
                INSERT INTO field_types(
                    account_id, key, label_ru, label_en, category, validator,
                    builtin, position, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?, ?)
                ON CONFLICT(account_id, key) DO NOTHING
                """,
                (account_id, key, ru, en, category, validator, position, now, now),
            )

    def list_field_types(self, account_id: str) -> tuple[FieldType, ...]:
        with self.database.transaction() as connection:
            self._ensure_field_types(connection, account_id)
        rows = self.database.connection.execute(
            """
            SELECT key, label_ru, label_en, category, validator, builtin
            FROM field_types WHERE account_id = ? ORDER BY position, key
            """,
            (account_id,),
        ).fetchall()
        return tuple(_field_type(row) for row in rows)

    def get_field_type(self, account_id: str, key: str) -> FieldType:
        self.list_field_types(account_id)
        row = self.database.connection.execute(
            """
            SELECT key, label_ru, label_en, category, validator, builtin
            FROM field_types WHERE account_id = ? AND key = ?
            """,
            (account_id, key),
        ).fetchone()
        if row is None:
            raise VaultNotFoundError("Field type not found")
        return _field_type(row)

    def field_type_validator(self, account_id: str, key: str) -> str:
        self.list_field_types(account_id)
        row = self.database.connection.execute(
            "SELECT validator FROM field_types WHERE account_id = ? AND key = ?",
            (account_id, key),
        ).fetchone()
        if row is None:
            raise VaultError("Unknown identity field type")
        return row["validator"]

    def create_field_type(
        self,
        account_id: str,
        *,
        key: str,
        label_ru: str,
        label_en: str,
        category: str = "other",
        validator: str = "text",
    ) -> FieldType:
        _validate_reference_key(key)
        if validator not in VALIDATORS:
            raise VaultError("Unknown field value validator")
        if not label_ru.strip() or not label_en.strip():
            raise VaultError("Field type labels are required")
        now = timestamp()
        with self.database.transaction() as connection:
            self._ensure_field_types(connection, account_id)
            position = connection.execute(
                "SELECT COALESCE(MAX(position), -1) + 1 FROM field_types WHERE account_id = ?",
                (account_id,),
            ).fetchone()[0]
            try:
                connection.execute(
                    """
                    INSERT INTO field_types(
                        account_id, key, label_ru, label_en, category, validator,
                        builtin, position, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?, ?)
                    """,
                    (
                        account_id,
                        key,
                        label_ru.strip(),
                        label_en.strip(),
                        category,
                        validator,
                        position,
                        now,
                        now,
                    ),
                )
            except sqlite3.IntegrityError as error:
                raise VaultConflictError("Field type key is already used") from error
        return self.get_field_type(account_id, key)

    def update_field_type(
        self, account_id: str, key: str, *, label_ru: str, label_en: str
    ) -> FieldType:
        if not label_ru.strip() or not label_en.strip():
            raise VaultError("Field type labels are required")
        with self.database.transaction() as connection:
            cursor = connection.execute(
                """
                UPDATE field_types SET label_ru = ?, label_en = ?, updated_at = ?
                WHERE account_id = ? AND key = ?
                """,
                (label_ru.strip(), label_en.strip(), timestamp(), account_id, key),
            )
            if cursor.rowcount == 0:
                raise VaultNotFoundError("Field type not found")
        return self.get_field_type(account_id, key)

    def delete_field_type(self, account_id: str, key: str) -> None:
        with self.database.transaction() as connection:
            row = connection.execute(
                "SELECT builtin FROM field_types WHERE account_id = ? AND key = ?",
                (account_id, key),
            ).fetchone()
            if row is None:
                raise VaultNotFoundError("Field type not found")
            if row["builtin"]:
                raise VaultConflictError("Built-in field types cannot be deleted")
            used = connection.execute(
                "SELECT 1 FROM identity_fields WHERE account_id = ? AND field_type = ? LIMIT 1",
                (account_id, key),
            ).fetchone()
            if used is not None:
                raise VaultConflictError("Field type is used by saved fields")
            connection.execute(
                "DELETE FROM field_types WHERE account_id = ? AND key = ?",
                (account_id, key),
            )

    def create_field(
        self,
        account_id: str,
        person_id: str,
        *,
        reference_key: str,
        field_type: str,
        label: str,
        value: str,
        expires_at: str | None = None,
        confirmed_at: str | None = None,
        confirmed_by: str | None = None,
        memberships: dict[str, tuple[int, bool]] | None = None,
    ) -> IdentityField:
        self.get_person(account_id, person_id)
        _validate_reference_key(reference_key)
        validator = self.field_type_validator(account_id, field_type)
        if not label.strip() or not value:
            raise VaultError("Field label and value are required")
        validate_field_value(validator, value)
        _validate_optional_timestamp("expires_at", expires_at)
        _validate_optional_timestamp("confirmed_at", confirmed_at)
        field_id = str(uuid.uuid4())
        now = timestamp()
        try:
            with self.database.transaction() as connection:
                connection.execute(
                    """
                    INSERT INTO identity_fields(
                        id, account_id, person_id, reference_key, field_type, label, value,
                        expires_at, confirmed_at, confirmed_by, version, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
                    """,
                    (
                        field_id,
                        account_id,
                        person_id,
                        reference_key,
                        field_type,
                        label.strip(),
                        value,
                        expires_at,
                        confirmed_at,
                        confirmed_by if confirmed_at else None,
                        now,
                        now,
                    ),
                )
                self._set_field_memberships(
                    connection, account_id, person_id, field_id, memberships
                )
        except sqlite3.IntegrityError as error:
            raise VaultConflictError("Reference key is already used for this person") from error
        return self.get_field(account_id, field_id)

    def get_field(self, account_id: str, field_id: str) -> IdentityField:
        row = self.database.connection.execute(
            "SELECT * FROM identity_fields WHERE id = ? AND account_id = ?",
            (field_id, account_id),
        ).fetchone()
        if row is None:
            raise VaultNotFoundError("Identity field not found")
        return _identity_field(row)

    def get_field_by_reference(
        self, account_id: str, person_id: str, reference_key: str
    ) -> IdentityField:
        row = self.database.connection.execute(
            """
            SELECT * FROM identity_fields
            WHERE account_id = ? AND person_id = ? AND reference_key = ?
            """,
            (account_id, person_id, reference_key),
        ).fetchone()
        if row is None:
            raise VaultNotFoundError("Identity field reference is broken")
        return _identity_field(row)

    def list_fields(
        self,
        account_id: str,
        person_id: str | None = None,
    ) -> tuple[IdentityField, ...]:
        if person_id is None:
            rows = self.database.connection.execute(
                "SELECT * FROM identity_fields WHERE account_id = ? ORDER BY label, id",
                (account_id,),
            ).fetchall()
        else:
            self.get_person(account_id, person_id)
            rows = self.database.connection.execute(
                """
                SELECT * FROM identity_fields
                WHERE account_id = ? AND person_id = ? ORDER BY label, id
                """,
                (account_id, person_id),
            ).fetchall()
        return tuple(_identity_field(row) for row in rows)

    def update_field(
        self,
        account_id: str,
        field_id: str,
        *,
        label: str,
        value: str,
        expires_at: str | None,
        confirmed_at: str | None,
        expected_version: int,
        confirmed_by: str | None = None,
        memberships: dict[str, tuple[int, bool]] | None = None,
    ) -> IdentityField:
        if not label.strip() or not value:
            raise VaultError("Field label and value are required")
        current = self.get_field(account_id, field_id)
        validator = self.field_type_validator(account_id, current.field_type)
        validate_field_value(validator, value)
        _validate_optional_timestamp("expires_at", expires_at)
        _validate_optional_timestamp("confirmed_at", confirmed_at)
        with self.database.transaction() as connection:
            cursor = connection.execute(
                """
                UPDATE identity_fields
                SET label = ?, value = ?, expires_at = ?, confirmed_at = ?, confirmed_by = ?,
                    version = version + 1, updated_at = ?
                WHERE id = ? AND account_id = ? AND version = ?
                """,
                (
                    label.strip(),
                    value,
                    expires_at,
                    confirmed_at,
                    confirmed_by if confirmed_at else None,
                    timestamp(),
                    field_id,
                    account_id,
                    expected_version,
                ),
            )
            if cursor.rowcount == 0:
                self._raise_missing_or_conflict("identity_fields", account_id, field_id)
            self._set_field_memberships(
                connection, account_id, current.person_id, field_id, memberships
            )
            self._invalidate(connection, account_id, "field", field_id)
        return self.get_field(account_id, field_id)

    def _set_field_memberships(self, connection, account_id, person_id, field_id, memberships):
        for group_id, (version, included) in (memberships or {}).items():
            group = self.get_group(account_id, group_id)
            if group.person_id != person_id:
                raise VaultError("Group and field must belong to the same person")
            if group.version != version:
                raise VaultConflictError("Group changed; reload membership")
            if (field_id in group.field_ids) == included:
                continue
            members = tuple(fid for fid in group.field_ids if fid != field_id)
            if included:
                members += (field_id,)
            self._replace_group_members(
                connection,
                group_id,
                tuple(fid for fid in members if fid not in group.missing_fields),
            )
            connection.execute(
                "UPDATE data_groups SET version = version + 1, updated_at = ? WHERE id = ?",
                (timestamp(), group_id),
            )
            self._invalidate(connection, account_id, "group", group_id)

    def delete_field(
        self, account_id: str, field_id: str, *, connection: sqlite3.Connection | None = None
    ) -> None:
        current = self.get_field(account_id, field_id)
        groups = self.database.connection.execute(
            "SELECT group_id FROM data_group_members WHERE field_id = ?", (field_id,)
        ).fetchall()
        with (
            nullcontext(connection)
            if connection is not None
            else self.database.transaction() as connection
        ):
            self._invalidate(connection, account_id, "field", field_id)
            for group in groups:
                # Retain metadata-only broken references until a human repairs
                # the group. A nonempty group must not silently drop deleted data.
                connection.execute(
                    "INSERT INTO data_group_missing_fields(group_id, field_id, label) "
                    "VALUES (?, ?, ?)",
                    (group["group_id"], field_id, current.label),
                )
                self._invalidate(connection, account_id, "group", group["group_id"])
                connection.execute(
                    """
                    UPDATE data_groups
                    SET version = version + 1, updated_at = ?
                    WHERE id = ? AND account_id = ?
                    """,
                    (timestamp(), group["group_id"], account_id),
                )
            connection.execute(
                "DELETE FROM identity_fields WHERE id = ? AND account_id = ?",
                (field_id, account_id),
            )

    def create_group(
        self,
        account_id: str,
        person_id: str,
        *,
        reference_key: str,
        name: str,
        description: str | None = None,
        search_tags: tuple[str, ...] = (),
        field_ids: tuple[str, ...] = (),
    ) -> DataGroup:
        self.get_person(account_id, person_id)
        _validate_reference_key(reference_key)
        if not name.strip():
            raise VaultError("Group name cannot be blank")
        self._validate_group_fields(account_id, person_id, field_ids)
        group_id = str(uuid.uuid4())
        now = timestamp()
        try:
            with self.database.transaction() as connection:
                connection.execute(
                    """
                    INSERT INTO data_groups(
                        id, account_id, person_id, reference_key, name, description,
                        search_tags, version, created_at, updated_at, position
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?, (
                        SELECT COALESCE(MAX(position), 0) + 1 FROM data_groups WHERE person_id = ?
                    ))
                    """,
                    (
                        group_id,
                        account_id,
                        person_id,
                        reference_key,
                        name.strip(),
                        description.strip() if description else None,
                        json.dumps(sorted(set(search_tags))),
                        now,
                        now,
                        person_id,
                    ),
                )
                self._replace_group_members(connection, group_id, field_ids)
        except sqlite3.IntegrityError as error:
            raise VaultConflictError("Group reference key is already used") from error
        return self.get_group(account_id, group_id)

    def get_group(self, account_id: str, group_id: str) -> DataGroup:
        row = self.database.connection.execute(
            "SELECT * FROM data_groups WHERE id = ? AND account_id = ?",
            (group_id, account_id),
        ).fetchone()
        if row is None:
            raise VaultNotFoundError("Data group not found")
        return self._group_from_row(row)

    def get_group_by_reference(
        self, account_id: str, person_id: str, reference_key: str
    ) -> DataGroup:
        row = self.database.connection.execute(
            """
            SELECT * FROM data_groups
            WHERE account_id = ? AND person_id = ? AND reference_key = ?
            """,
            (account_id, person_id, reference_key),
        ).fetchone()
        if row is None:
            raise VaultNotFoundError("Data group reference is broken")
        return self._group_from_row(row)

    def list_groups(self, account_id: str, person_id: str | None = None) -> tuple[DataGroup, ...]:
        if person_id is None:
            rows = self.database.connection.execute(
                "SELECT * FROM data_groups WHERE account_id = ? ORDER BY position, rowid",
                (account_id,),
            ).fetchall()
        else:
            self.get_person(account_id, person_id)
            rows = self.database.connection.execute(
                """
                SELECT * FROM data_groups
                WHERE account_id = ? AND person_id = ? ORDER BY position, rowid
                """,
                (account_id, person_id),
            ).fetchall()
        return tuple(self._group_from_row(row) for row in rows)

    def update_group(
        self,
        account_id: str,
        group_id: str,
        *,
        name: str,
        description: str | None,
        search_tags: tuple[str, ...],
        field_ids: tuple[str, ...],
        expected_version: int,
        keep_missing: tuple[str, ...] = (),
    ) -> DataGroup:
        current = self.get_group(account_id, group_id)
        if not name.strip():
            raise VaultError("Group name cannot be blank")
        self._validate_group_fields(account_id, current.person_id, field_ids)
        with self.database.transaction() as connection:
            cursor = connection.execute(
                """
                UPDATE data_groups
                SET name = ?, description = ?, search_tags = ?,
                    version = version + 1, updated_at = ?
                WHERE id = ? AND account_id = ? AND version = ?
                """,
                (
                    name.strip(),
                    description.strip() if description else None,
                    json.dumps(sorted(set(search_tags))),
                    timestamp(),
                    group_id,
                    account_id,
                    expected_version,
                ),
            )
            if cursor.rowcount == 0:
                self._raise_missing_or_conflict("data_groups", account_id, group_id)
            connection.execute(
                "DELETE FROM data_group_missing_fields WHERE group_id=? "
                "AND field_id NOT IN (SELECT value FROM json_each(?))",
                (group_id, json.dumps(keep_missing)),
            )
            self._replace_group_members(connection, group_id, field_ids)
            self._invalidate(connection, account_id, "group", group_id)
        return self.get_group(account_id, group_id)

    def order_groups(self, account_id: str, person_id: str, group_ids: Sequence[str]) -> None:
        """Show the person's sections in this order. Scenarios do not depend on it."""
        with self.database.transaction() as connection:
            connection.executemany(
                "UPDATE data_groups SET position = ? "
                "WHERE id = ? AND account_id = ? AND person_id = ?",
                [
                    (position, group_id, account_id, person_id)
                    for position, group_id in enumerate(group_ids, 1)
                ],
            )

    def delete_group(
        self, account_id: str, group_id: str, *, connection: sqlite3.Connection | None = None
    ) -> None:
        self.get_group(account_id, group_id)
        with (
            nullcontext(connection)
            if connection is not None
            else self.database.transaction() as connection
        ):
            self._invalidate(connection, account_id, "group", group_id)
            connection.execute(
                "DELETE FROM data_groups WHERE id = ? AND account_id = ?",
                (group_id, account_id),
            )

    def _group_from_row(self, row: sqlite3.Row) -> DataGroup:
        members = self.database.connection.execute(
            """
            SELECT field_id FROM data_group_members
            WHERE group_id = ? ORDER BY position, field_id
            """,
            (row["id"],),
        ).fetchall()
        missing = {
            item["field_id"]: item["label"]
            for item in self.database.connection.execute(
                "SELECT field_id, label FROM data_group_missing_fields "
                "WHERE group_id=? ORDER BY field_id",
                (row["id"],),
            )
        }
        return DataGroup(
            id=row["id"],
            account_id=row["account_id"],
            person_id=row["person_id"],
            reference_key=row["reference_key"],
            name=row["name"],
            description=row["description"],
            search_tags=tuple(json.loads(row["search_tags"])),
            field_ids=tuple(member["field_id"] for member in members) + tuple(missing),
            missing_fields=missing,
            version=row["version"],
            created_at=row["created_at"],
        )

    def _validate_group_fields(
        self, account_id: str, person_id: str, field_ids: tuple[str, ...]
    ) -> None:
        if len(field_ids) != len(set(field_ids)):
            raise VaultError("A field may appear only once in a group")
        for field_id in field_ids:
            identity_field = self.get_field(account_id, field_id)
            if identity_field.person_id != person_id:
                raise VaultError("A group can contain fields from only one person")

    @staticmethod
    def _replace_group_members(
        connection: sqlite3.Connection, group_id: str, field_ids: tuple[str, ...]
    ) -> None:
        connection.execute("DELETE FROM data_group_members WHERE group_id = ?", (group_id,))
        connection.executemany(
            "INSERT INTO data_group_members(group_id, field_id, position) VALUES (?, ?, ?)",
            ((group_id, field_id, index) for index, field_id in enumerate(field_ids)),
        )

    @staticmethod
    def _invalidate(
        connection: sqlite3.Connection, account_id: str, object_type: str, object_id: str
    ) -> None:
        now = timestamp()
        connection.execute(
            """
            UPDATE preflight_snapshots
            SET invalidated_at = ?
            WHERE account_id = ? AND invalidated_at IS NULL AND id IN (
                SELECT snapshot_id FROM preflight_dependencies
                WHERE account_id = ? AND object_type = ? AND object_id = ?
            )
            """,
            (now, account_id, account_id, object_type, object_id),
        )
        connection.execute(
            """
            UPDATE call_tasks
            SET status = 'validating', updated_at = ?
            WHERE account_id = ? AND status != 'archived' AND id IN (
                SELECT p.task_id
                FROM preflight_snapshots p
                JOIN preflight_dependencies d ON d.snapshot_id = p.id
                WHERE d.account_id = ? AND d.object_type = ? AND d.object_id = ?
            )
            """,
            (now, account_id, account_id, object_type, object_id),
        )

    def _raise_missing_or_conflict(self, table: str, account_id: str, object_id: str) -> None:
        row = self.database.connection.execute(
            f"SELECT 1 FROM {table} WHERE id = ? AND account_id = ?",
            (object_id, account_id),
        ).fetchone()
        if row is None:
            raise VaultNotFoundError("Object not found")
        raise VaultConflictError("Object was changed by another request")


def _validate_reference_key(value: str) -> None:
    if not REFERENCE_KEY.fullmatch(value):
        raise VaultError("Reference key must be a stable lowercase dotted identifier")


def validate_field_value(validator: str, value: str) -> None:
    if validator == "phone" and not E164.fullmatch(value):
        raise VaultError("Phone value must use E.164 format")
    if validator == "email" and not EMAIL.fullmatch(value):
        raise VaultError("Email value has an invalid format")
    if validator == "date":
        try:
            date.fromisoformat(value)
        except ValueError as error:
            raise VaultError("Date value must use ISO date format") from error


def _field_type(row: object) -> FieldType:
    return FieldType(
        key=row["key"],
        label_ru=row["label_ru"],
        label_en=row["label_en"],
        category=row["category"],
        validator=row["validator"],
        builtin=bool(row["builtin"]),
    )


def _validate_optional_timestamp(name: str, value: str | None) -> None:
    if value is None:
        return
    try:
        datetime.fromisoformat(value)
    except ValueError as error:
        raise VaultError(f"{name} must use ISO 8601 format") from error


def _person(row: object) -> PersonProfile:
    return PersonProfile(
        id=row["id"],
        account_id=row["account_id"],
        kind=row["kind"],
        display_name=row["display_name"],
        version=row["version"],
    )


def _identity_field(row: object) -> IdentityField:
    return IdentityField(
        id=row["id"],
        account_id=row["account_id"],
        person_id=row["person_id"],
        reference_key=row["reference_key"],
        field_type=row["field_type"],
        label=row["label"],
        value=row["value"],
        expires_at=row["expires_at"],
        confirmed_at=row["confirmed_at"],
        confirmed_by=row["confirmed_by"],
        version=row["version"],
    )
