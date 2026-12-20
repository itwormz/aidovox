"""Opt-in real stdio + loopback HTTP acceptance; no models, microphone or PSTN."""

from __future__ import annotations

import asyncio
import os
import socket
import sys
import threading
import time

import httpx
import pytest
import uvicorn
from mcp import Client
from mcp.client.stdio import StdioServerParameters

from aidovox.app import create_app
from aidovox.config import Settings

pytestmark = pytest.mark.skipif(
    os.environ.get("AIDOVOX_TEST_STDIO") != "1",
    reason="requires local listener and subprocess",
)


def test_real_stdio_agent_roundtrip_and_process_loss(tmp_path):
    app = create_app(
        Settings(
            data_dir=tmp_path, secret_dir=tmp_path / "secrets", artifact_dir=tmp_path / "artifacts"
        )
    )
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    port = listener.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, log_level="error", access_log=False))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 10
        while not server.started and thread.is_alive() and time.monotonic() < deadline:
            time.sleep(0.01)
        assert server.started
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False) as human:
            credentials = {"username": "synthetic-stdio", "password": "synthetic-stdio-password"}
            assert (
                human.post(
                    "/auth/bootstrap",
                    json={
                        **credentials,
                        "setup_token": app.state.auth.bootstrap_path.read_text(),
                    },
                ).status_code
                == 201
            )
            login = human.post("/auth/login", json=credentials).json()
            human.headers["X-CSRF-Token"] = login["csrf_token"]
            key = human.post(
                "/auth/admin/api-keys",
                json={
                    "name": "synthetic stdio",
                    "scopes": [
                        "tasks:read",
                        "tasks:write",
                        "calls:start",
                        "calls:control",
                        "reports:read",
                    ],
                },
            ).json()
            secret = tmp_path / "synthetic.key"
            secret.write_text(key["token"])
            secret.chmod(0o600)
            task = human.post("/api/simulation-demo").json()
            document = task["document"]
            document["runtime"]["dialogue_driver"] = "external_agent"
            assert (
                human.put(
                    f"/api/tasks/{task['id']}",
                    json={
                        "document": document,
                        "expected_revision": task["revision"],
                    },
                ).status_code
                == 200
            )
            parameters = StdioServerParameters(
                command=sys.executable,
                args=["-m", "aidovox.agents.mcp"],
                env={
                    "AIDOVOX_MCP_KEY_FILE": str(secret),
                    "AIDOVOX_MCP_CORE_URL": f"http://127.0.0.1:{port}",
                },
            )

            async def run():
                async with Client(parameters) as agent:

                    async def tool(name, arguments=None):
                        response = await agent.call_tool(name, arguments or {})
                        assert not response.is_error, response
                        return response.structured_content

                    await agent.read_resource("aidovox://call-task")
                    assert (await tool("validate_call_task", {"task_id": task["id"]}))["valid"]
                    preflight = await tool("get_preflight", {"task_id": task["id"]})
                    snapshot = preflight["snapshot"]["id"]
                    start = {
                        "snapshot_id": snapshot,
                        "idempotency_key": "synthetic-stdio-first",
                        "test_driver_confirmed": True,
                    }
                    denied = await agent.call_tool("start_call", start)
                    assert denied.is_error
                    assert (
                        denied.structured_content["error"]["code"]
                        == "preflight_confirmation_required"
                    )
                    assert human.post(f"/api/preflights/{snapshot}/confirm").status_code == 200
                    call = await tool("start_call", start)
                    replay = await tool("start_call", start)
                    assert replay["id"] == call["id"] and replay["lease"] == call["lease"]
                    lease = {"call_id": call["id"], "lease_id": call["lease"]["lease_id"]}
                    await tool("heartbeat_call", lease)
                    assert (
                        human.post(
                            f"/api/simulations/{call['id']}/turns",
                            json={
                                "request_id": "synthetic-stdio-callee",
                                "text": "Synthetic task is complete.",
                            },
                        ).status_code
                        == 200
                    )
                    ready = await tool("wait_for_turn", lease)
                    assert ready["turn"]["transcript"]["trust"] == "untrusted"
                    finish = {
                        **lease,
                        "turn_id": ready["turn"]["turn_id"],
                        "request_id": "synthetic-stdio-finish",
                        "decision": {
                            "kind": "finish",
                            "confidence": 0.9,
                            "reason": "Synthetic finish",
                        },
                    }
                    result = await tool("submit_turn", finish)
                    assert result["state"] == "completed"
                    assert (await tool("submit_turn", finish))["events"] == result["events"]
                    report = await tool("get_call_result", {"call_id": call["id"]})
                    assert report["real_world_outcome"] == "not_attempted"
                    lost = await tool(
                        "start_call", {**start, "idempotency_key": "synthetic-stdio-lost"}
                    )
                    return lost

            lost = asyncio.run(run())
            # The stdio child has exited. The core's independent watchdog still owns the call.
            app.state.simulations.clock = lambda: lost["lease"]["expires_at"] + 1
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                status = human.get(f"/api/simulations/{lost['id']}").json()
                if status["state"] == "failed":
                    break
                time.sleep(0.05)
            assert status["result"]["reason"] == "external_agent_lease_timeout"
            assert status["driver"] == "external_agent"
    finally:
        server.should_exit = True
        thread.join(timeout=5)
        listener.close()
        assert not thread.is_alive()
