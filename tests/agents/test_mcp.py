from __future__ import annotations

import asyncio
import json

import pytest
from mcp import Client, MCPError, types


def agent_key(client, scopes):
    key = client.post("/auth/admin/api-keys", json={"name": "synthetic MCP", "scopes": scopes})
    assert key.status_code == 201
    return key.json()


def command(client, key, name, arguments=None):
    return client.post(
        f"/api/agent/tools/{name}",
        json=arguments or {},
        headers={"Authorization": f"Bearer {key['token']}"},
    )


def test_agent_facade_scopes_confirmation_and_private_audit(instance):
    app, client, account, task, snapshot = instance
    key = agent_key(client, ["tasks:read"])
    client.cookies.clear()
    schema = command(client, key, "get_call_task_schema")
    assert schema.status_code == 200
    assert "schema" in schema.json() and "template" in schema.json()
    assert (
        command(client, key, "create_call_task", {"document": task["document"]}).status_code == 403
    )
    assert (
        command(client, key, "get_call_task_schema", {"secret": "synthetic-canary"}).status_code
        == 422
    )
    rows = app.state.database.connection.execute("SELECT * FROM agent_commands").fetchall()
    assert len(rows) == 3
    assert {r["outcome"] for r in rows} == {"ok", "forbidden", "invalid_arguments"}
    assert all(r["account_id"] == account and r["key_id"] == key["id"] for r in rows)
    encoded = json.dumps([dict(row) for row in rows])
    assert key["token"] not in encoded and "synthetic-canary" not in encoded
    assert json.loads(rows[0]["scopes"]) == ["tasks:read"]
    app.state.auth.revoke_api_key(account, key["id"])
    assert command(client, key, "get_call_task_schema").status_code == 401


def test_mcp_does_not_supply_human_approval_or_fictitious_retry(instance):
    app, client, account, task, snapshot = instance
    key = agent_key(client, ["tasks:read", "tasks:write", "calls:start", "calls:control"])
    client.cookies.clear()
    assert command(client, key, "validate_call_task", {"task_id": task["id"]}).json()["valid"]
    result = command(
        client,
        key,
        "start_call",
        {
            "snapshot_id": snapshot,
            "idempotency_key": "synthetic-mcp-start",
            "test_driver_confirmed": True,
        },
    )
    assert result.status_code == 409
    assert result.json()["detail"]["code"] == "preflight_confirmation_required"
    assert (
        command(
            client,
            key,
            "resolve_approval",
            {
                "call_id": "synthetic-call",
                "approval_id": "synthetic-approval",
                "approved": True,
            },
        ).status_code
        == 403
    )
    retry = command(client, key, "schedule_retry", {"task_id": task["id"]})
    assert retry.status_code == 200
    assert retry.json()["task_id"] == task["id"]
    due = command(client, key, "list_due_tasks")
    assert due.status_code == 200
    assert "due" in due.json()


def test_mcp_transport_private_file_and_loopback_only(tmp_path):
    from aidovox.agents.mcp import Connection

    secret = tmp_path / "synthetic.key"
    secret.write_text("synthetic-private-key")
    secret.chmod(0o600)
    connection = Connection("http://127.0.0.1:8080", secret)
    assert "synthetic-private-key" not in repr(connection)
    for url in [
        "http://example.invalid",
        "https://example.invalid",
        "http://user@127.0.0.1",
        "http://127.0.0.1/path",
        "http://localhost",
        "file:///tmp/synthetic",
    ]:
        with pytest.raises(ValueError):
            Connection(url, secret)
    secret.chmod(0o644)
    with pytest.raises(PermissionError):
        connection.read_key()
    secret.chmod(0o600)
    assert connection.read_key() == "synthetic-private-key"
    link = tmp_path / "link.key"
    link.symlink_to(secret)
    with pytest.raises(PermissionError):
        Connection("http://127.0.0.1:8080", link).read_key()


def test_sdk_server_lists_tools_resources_and_sanitizes_transport_errors(tmp_path):
    from aidovox.agents.mcp import build_server

    calls = []

    async def request(name, arguments):
        calls.append((name, arguments))
        return {"schema": {"type": "object"}, "template": {"schema_version": "1"}}

    async def run():
        async with Client(build_server(request)) as client:
            tools = await client.list_tools()
            names = {tool.name for tool in tools.tools}
            assert {
                "start_call",
                "submit_turn",
                "wait_for_turn",
                "heartbeat_call",
                "disconnect_call",
            } <= names
            result = await client.call_tool("get_call_task_schema", {})
            assert not result.is_error
            resources = await client.list_resources()
            assert resources.resources[0].uri == "aidovox://call-task"
            await client.read_resource("aidovox://call-task")
            assert calls == [("get_call_task_schema", {}), ("get_call_task_schema", {})]

    asyncio.run(run())


def test_mcp_builtin_start_remains_idempotent(instance):
    app, client, account, task, snapshot = instance
    key = agent_key(client, ["calls:start", "calls:control"])
    assert client.post(f"/api/preflights/{snapshot}/confirm").status_code == 200
    client.cookies.clear()
    arguments = {
        "snapshot_id": snapshot,
        "idempotency_key": "synthetic-mcp-replay",
        "test_driver_confirmed": True,
    }
    first = command(client, key, "start_call", arguments)
    assert first.status_code == 200
    replay = command(client, key, "start_call", arguments)
    assert replay.status_code == 200
    assert first.json()["id"] == replay.json()["id"]


def test_resource_errors_name_their_code_and_nothing_private():
    from aidovox.agents.mcp import build_server

    async def request(name, arguments):
        raise RuntimeError("synthetic-private-canary")

    async def run():
        async with Client(build_server(request)) as client:
            for uri, code, message in (
                ("aidovox://call-task", types.INTERNAL_ERROR, "core_request_failed"),
                ("aidovox://synthetic-unknown", types.INVALID_PARAMS, "unknown_resource"),
            ):
                with pytest.raises(MCPError) as raised:
                    await client.read_resource(uri)
                assert (raised.value.code, raised.value.message) == (code, message)
                assert "canary" not in str(raised.value)

    asyncio.run(run())


def test_mcp_errors_preserve_only_safe_codes(tmp_path):
    from aidovox.agents.mcp import CoreRequestError, build_server

    async def request(name, arguments):
        if name == "start_call":
            raise CoreRequestError("preflight_confirmation_required", 409)
        raise RuntimeError("synthetic-private-canary")

    async def run():
        async with Client(build_server(request)) as client:
            result = await client.call_tool(
                "start_call",
                {
                    "snapshot_id": "synthetic",
                    "idempotency_key": "synthetic-start",
                    "test_driver_confirmed": True,
                },
            )
            assert result.is_error
            assert result.structured_content == {
                "error": {"code": "preflight_confirmation_required", "status": 409}
            }
            failure = await client.call_tool("get_call_task_schema", {})
            assert failure.is_error
            assert "synthetic-private-canary" not in str(failure)
            assert failure.structured_content["error"]["code"] == "core_request_failed"

    asyncio.run(run())


def test_human_can_review_exact_mcp_snapshot_without_replacing_it(instance):
    app, client, account, task, snapshot = instance
    key = agent_key(client, ["tasks:read", "tasks:write"])
    cookie = dict(client.cookies)
    client.cookies.clear()
    preview = command(client, key, "get_preflight", {"task_id": task["id"]}).json()
    snapshot_id = preview["snapshot"]["id"]
    assert preview["review_path"] == f"/#preflight-{snapshot_id}"
    path = f"/api/preflights/{snapshot_id}"
    assert client.get(path, headers={"Authorization": f"Bearer {key['token']}"}).status_code == 403
    client.cookies.update(cookie)
    exact = client.get(path)
    assert exact.status_code == 200
    assert exact.json()["snapshot"]["id"] == snapshot_id
    assert "context_values" not in exact.json()["snapshot"]
    assert exact.json()["task"]["id"] == task["id"]
    assert client.post(f"{path}/confirm").status_code == 200
    assert app.state.database.connection.execute(
        "SELECT confirmed_at FROM preflight_snapshots WHERE id=?",
        (snapshot_id,),
    ).fetchone()[0]
    client.post(f"/api/tasks/{task['id']}/preflight")
    assert client.get(path).status_code == 409
