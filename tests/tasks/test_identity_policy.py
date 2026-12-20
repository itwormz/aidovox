from __future__ import annotations

from copy import deepcopy
from pathlib import Path

import pytest
import yaml

from aidovox.auth import hash_password, timestamp
from aidovox.identity.vault import (
    IdentityVault,
    VaultConflictError,
    VaultError,
    VaultNotFoundError,
)
from aidovox.storage.database import Database
from aidovox.tasks.policy import PolicyDeniedError, PolicyResolver
from aidovox.tasks.schema import TaskDocument
from aidovox.tasks.store import TaskConflictError, TaskNotFoundError, TaskStore


def test_fields_can_belong_to_multiple_groups_but_not_another_person(tmp_path: Path) -> None:
    database = _database(tmp_path)
    try:
        account_id = _create_account(database, "account-one", role="administrator")
        vault = IdentityVault(database)
        owner = vault.owner(account_id)
        represented = vault.create_represented_person(account_id, "Example Person")
        first_name = vault.create_field(
            account_id,
            owner.id,
            reference_key="identity.first_name",
            field_type="first_name",
            label="First name",
            value="Example",
        )
        contact = vault.create_field(
            account_id,
            owner.id,
            reference_key="contact.phone",
            field_type="phone",
            label="Callback phone",
            value="+" + "1" + "0" * 10,
        )
        other_person_field = vault.create_field(
            account_id,
            represented.id,
            reference_key="identity.first_name",
            field_type="first_name",
            label="First name",
            value="Other",
        )

        identity = vault.create_group(
            account_id,
            owner.id,
            reference_key="basic_identity",
            name="Basic identity",
            field_ids=(first_name.id,),
        )
        contact_group = vault.create_group(
            account_id,
            owner.id,
            reference_key="contact_details",
            name="Contact details",
            field_ids=(first_name.id, contact.id),
        )

        assert first_name.id in identity.field_ids
        assert first_name.id in contact_group.field_ids
        with pytest.raises(VaultError, match="only one person"):
            vault.create_group(
                account_id,
                owner.id,
                reference_key="invalid_group",
                name="Invalid group",
                field_ids=(other_person_field.id,),
            )
    finally:
        database.close()


def test_vault_enforces_account_scope_and_optimistic_versions(tmp_path: Path) -> None:
    database = _database(tmp_path)
    try:
        first_account = _create_account(database, "account-one", role="administrator")
        second_account = _create_account(database, "account-two", role="user")
        vault = IdentityVault(database)
        owner = vault.owner(first_account)
        identity_field = vault.create_field(
            first_account,
            owner.id,
            reference_key="identity.preferred_name",
            field_type="preferred_name",
            label="Preferred name",
            value="Example",
        )

        with pytest.raises(VaultNotFoundError):
            vault.get_field(second_account, identity_field.id)
        updated = vault.update_field(
            first_account,
            identity_field.id,
            label="Preferred name",
            value="Updated",
            expires_at=None,
            confirmed_at=timestamp(),
            expected_version=1,
        )
        assert updated.version == 2
        with pytest.raises(VaultConflictError, match="changed"):
            vault.update_field(
                first_account,
                identity_field.id,
                label="Preferred name",
                value="Stale write",
                expires_at=None,
                confirmed_at=None,
                expected_version=1,
            )
    finally:
        database.close()


def test_policy_is_default_deny_and_preflight_becomes_stale(tmp_path: Path) -> None:
    database = _database(tmp_path)
    try:
        account_id = _create_account(database, "account-one", role="administrator")
        other_account = _create_account(database, "account-two", role="user")
        vault = IdentityVault(database)
        owner = vault.owner(account_id)
        first_name = vault.create_field(
            account_id,
            owner.id,
            reference_key="identity.first_name",
            field_type="first_name",
            label="First name",
            value="Example",
        )
        last_name = vault.create_field(
            account_id,
            owner.id,
            reference_key="identity.last_name",
            field_type="last_name",
            label="Last name",
            value="User",
            confirmed_at=timestamp(),
        )
        vault.create_field(
            account_id,
            owner.id,
            reference_key="contact.callback_phone",
            field_type="phone",
            label="Callback phone",
            value="+" + "1" + "0" * 10,
            confirmed_at=timestamp(),
        )
        vault.create_field(
            account_id,
            owner.id,
            reference_key="contact.email",
            field_type="email",
            label="Email",
            value="example" + "@" + "invalid.test",
        )
        vault.create_group(
            account_id,
            owner.id,
            reference_key="basic_identity",
            name="Basic identity",
            field_ids=(first_name.id, last_name.id),
        )
        task = _valid_task(owner.id)
        policy = PolicyResolver(vault)
        store = TaskStore(database, policy)
        record = store.create(account_id, task)
        snapshot = store.create_preflight(account_id, record.id)

        assert (
            policy.resolve_field_token(
                account_id,
                snapshot,
                policy.issue_field_token(snapshot, "participants.caller.identity.last_name"),
            )
            == "User"
        )
        with pytest.raises(PolicyDeniedError):
            policy.issue_field_token(snapshot, "participants.caller.identity.first_name")
        with pytest.raises(PolicyDeniedError):
            policy.issue_field_token(snapshot, "participants.caller.contact.email")

        phone_token = policy.issue_field_token(
            snapshot, "participants.caller.contact.callback_phone"
        )
        with pytest.raises(PolicyDeniedError, match="approval"):
            policy.resolve_field_token(account_id, snapshot, phone_token)
        assert (
            policy.resolve_field_token(account_id, snapshot, phone_token, approval_granted=True)
            == "+" + "1" + "0" * 10
        )

        policy.require_action(snapshot, "request_information")
        with pytest.raises(PolicyDeniedError):
            policy.require_action(snapshot, "unrelated_action")
        with pytest.raises(PolicyDeniedError, match="approval"):
            policy.require_action(snapshot, "accept_fee")

        with pytest.raises(TaskNotFoundError):
            store.get(other_account, record.id)
        vault.update_field(
            account_id,
            last_name.id,
            label="Last name",
            value="Updated",
            expires_at=None,
            confirmed_at=None,
            expected_version=1,
        )
        with pytest.raises(TaskConflictError, match="stale"):
            store.get_fresh_preflight(account_id, snapshot.id)
        assert store.get(account_id, record.id).status == "validating"
        with pytest.raises(TaskConflictError, match="changed"):
            store.save_revision(
                account_id,
                record.id,
                task,
                expected_revision=record.current_revision - 1,
            )
    finally:
        database.close()


def _database(tmp_path: Path) -> Database:
    database = Database(tmp_path / "instance.sqlite3")
    database.open()
    return database


def _create_account(database: Database, username: str, *, role: str) -> str:
    account_id = f"{username}-id"
    now = timestamp()
    with database.transaction() as connection:
        connection.execute(
            """
            INSERT INTO accounts(
                id, username, username_normalized, password_hash,
                role, status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, 'active', ?, ?)
            """,
            (account_id, username, username, hash_password("synthetic-password"), role, now, now),
        )
    return account_id


def _valid_task(owner_id: str) -> TaskDocument:
    raw = deepcopy(yaml.safe_load(Path("templates/call-task.yaml").read_text()))
    raw["target"]["phone_number"] = "+" + "1" + "0" * 10
    raw["schedule"].update(
        {
            "timezone": "Etc/UTC",
            "not_before": None,
            "expires_at": "2099-01-01T00:00:00+00:00",
        }
    )
    raw["schedule"]["allowed_window"].update({"start_local": "09:00:00", "end_local": "17:00:00"})
    raw["participants"]["caller"]["person_profile_id"] = owner_id
    raw["context"]["facts"] = {"order_number": "SYNTHETIC-001"}
    raw["disclosure"]["groups"] = [
        {"ref": "participants.caller.data_groups.basic_identity", "mode": "allowed"}
    ]
    raw["disclosure"]["fields"] = [
        {"ref": "context.facts.order_number", "mode": "allowed"},
        {"ref": "participants.caller.identity.first_name", "mode": "forbidden"},
        {
            "ref": "participants.caller.contact.callback_phone",
            "mode": "requires_approval",
        },
    ]
    raw["verification"]["fields"] = [
        {"ref": "context.facts.order_number", "method": "read_back_and_confirm"}
    ]
    raw["authority"]["monetary_limit"] = {"currency": "USD", "amount": 0}
    raw["conversation"]["language"].update(
        {"primary_locale": "en", "allowed_fallback_locales": ["en"]}
    )
    raw["safety"]["max_call_cost"] = {"currency": "USD", "amount": 10}
    raw["safety"]["max_task_total_cost"] = {"currency": "USD", "amount": 10}
    raw["written_followup"] = {
        "mode": "disabled",
        "channels": [],
        "request": [],
        "capture_promised_timeframe": False,
    }
    raw["output"]["summary_language"] = "en"
    task = TaskDocument.model_validate(raw)
    assert task.semantic_issues(for_execution=True) == ()
    return task
