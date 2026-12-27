"""Local stdio MCP transport. The running core owns all state and policy checks."""

from __future__ import annotations

import asyncio
import ipaddress
import json
import os
import stat
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from mcp import MCPError, types
from mcp.server import Server
from mcp.server.stdio import stdio_server

from aidovox.tasks.brief import WORKFLOW
from aidovox.web.agent import TOOLS

INSTRUCTIONS = (
    "AidoVox places real phone calls for the user. Before a call, interview the user: "
    "use get_call_brief, ask one topic at a time and never invent numbers, facts or "
    "permissions. Only the user confirms representation authority, recording consent and "
    "the paid call, in the web UI. Workflow: " + " ".join(WORKFLOW)
)

SAFE_CORE_CODES = frozenset(
    {
        "preflight_confirmation_required",
        "stale_revision_or_preflight",
        "task_validation_failed",
        "task_not_found",
        "invalid_arguments",
        "invalid_request",
        "human_session_required",
        "scoped_administrator_key_required",
        "instance_busy",
        "idempotency_conflict",
        "dialogue_engine_missing",
        "external_agent_required",
        "external_agent_mismatch",
        "external_agent_key_unavailable",
        "external_agent_not_enabled",
        "external_turn_stale",
        "external_dtmf_not_supported",
        "external_speech_not_supported",
        "turn_not_available",
        "call_is_terminal",
        "call_not_found",
        "result_not_ready",
        "coaching_disabled",
        "coaching_text_required",
        "scheduler_not_implemented_m9",
        "unknown_tool",
        "verification_field_not_declared",
        "verification_invalid_evidence",
        "already_dialed",
        "builtin_llm_required",
        "invalid_destination",
        "dial_request_not_found",
    }
)


class CoreRequestError(ValueError):
    def __init__(self, code: str, status: int | None = None):
        super().__init__(code)
        self.code, self.status = code, status


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Connection:
    def __init__(self, url: str, key_file: Path):
        parsed = urlsplit(url)
        try:
            loopback = ipaddress.ip_address(parsed.hostname or "").is_loopback
            port = parsed.port
        except ValueError:
            raise ValueError("MCP core must use a loopback IP address") from None
        if (
            not loopback
            or parsed.scheme != "http"
            or not port
            or parsed.username
            or parsed.password
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("MCP core must use a plain loopback HTTP origin with an explicit port")
        self.url, self.key_file = url.rstrip("/"), key_file

    def read_key(self) -> str:
        try:
            descriptor = os.open(self.key_file, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except OSError:
            raise PermissionError("MCP key must be a private regular file") from None
        with os.fdopen(descriptor, "rb") as source:
            info = os.fstat(source.fileno())
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_uid != os.getuid()
                or stat.S_IMODE(info.st_mode) not in {0o400, 0o600}
                or info.st_size > 4096
            ):
                raise PermissionError("MCP key must be an owner-only regular file")
            raw = source.read(4097).decode("ascii").strip()
        if not raw or any(character.isspace() for character in raw):
            raise ValueError("Invalid MCP key file")
        return raw

    async def request(self, name: str, arguments: dict) -> dict:
        return await asyncio.to_thread(self._request, name, arguments)

    def _request(self, name: str, arguments: dict) -> dict:
        if name not in TOOLS:
            raise ValueError("unknown_tool")
        request = Request(
            f"{self.url}/api/agent/tools/{name}",
            data=json.dumps(arguments).encode(),
            headers={
                "Authorization": f"Bearer {self.read_key()}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        # Credentials never follow redirects or environment proxy settings.
        try:
            with build_opener(ProxyHandler({}), NoRedirect()).open(request, timeout=15) as response:
                result = json.load(response)
                if name in ("get_preflight", "request_dial") and "review_path" in result:
                    result["review_url"] = self.url + result["review_path"]
                return result
        except HTTPError as error:
            code = {401: "authentication_required", 403: "insufficient_scope"}.get(
                error.code, "core_request_rejected"
            )
            try:
                detail = json.load(error).get("detail", {})
                if isinstance(detail, dict) and detail.get("code") in SAFE_CORE_CODES:
                    code = detail["code"]
            except (ValueError, AttributeError):
                pass
            raise CoreRequestError(code, error.code) from None
        except (URLError, OSError, ValueError):
            raise CoreRequestError("core_unavailable_or_invalid_response") from None


def build_server(request):
    async def list_tools(context, params):
        return types.ListToolsResult(
            tools=[
                types.Tool(
                    name=name, description=description, input_schema=model.model_json_schema()
                )
                for name, (model, _scope, description) in TOOLS.items()
            ]
        )

    async def call_tool(context, params):
        try:
            result = await request(params.name, params.arguments or {})
        except CoreRequestError as error:
            result = {"error": {"code": error.code, "status": error.status}}
        except Exception:
            # Transport and SDK error formatting must not echo credentials or arguments.
            result = {"error": {"code": "core_request_failed", "status": None}}
        return types.CallToolResult(
            content=[types.TextContent(type="text", text=json.dumps(result, ensure_ascii=False))],
            structured_content=result,
            is_error="error" in result,
        )

    async def list_resources(context, params):
        return types.ListResourcesResult(
            resources=[
                types.Resource(
                    uri="aidovox://call-task",
                    name="Call task schema and template",
                    mime_type="application/json",
                )
            ]
        )

    async def read_resource(context, params):
        if str(params.uri) != "aidovox://call-task":
            raise MCPError(types.INVALID_PARAMS, "unknown_resource")
        try:
            result = await request("get_call_task_schema", {})
        except Exception:
            raise MCPError(types.INTERNAL_ERROR, "core_request_failed") from None
        return types.ReadResourceResult(
            contents=[
                types.TextResourceContents(
                    uri=params.uri,
                    mime_type="application/json",
                    text=json.dumps(result, ensure_ascii=False),
                )
            ]
        )

    return Server(
        "aidovox",
        version="0.0.1",
        instructions=INSTRUCTIONS,
        on_list_tools=list_tools,
        on_call_tool=call_tool,
        on_list_resources=list_resources,
        on_read_resource=read_resource,
    )


async def serve(connection):
    # Fail before protocol startup; stderr receives only a fixed diagnostic in main().
    connection.read_key()
    server = build_server(connection.request)
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


def main():
    try:
        key_file = os.environ.get("AIDOVOX_MCP_KEY_FILE")
        if not key_file:
            raise ValueError("MCP key file required")
        connection = Connection(
            os.environ.get("AIDOVOX_MCP_CORE_URL", "http://127.0.0.1:8000"),
            Path(key_file).expanduser(),
        )
        asyncio.run(serve(connection))
    except KeyboardInterrupt:
        pass
    except Exception:
        print(
            "MCP startup or transport failed; check the local core and private key file.",
            file=sys.stderr,
        )
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
