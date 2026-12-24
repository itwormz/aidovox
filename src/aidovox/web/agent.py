"""Authenticated MCP operations, using the same services as the web workbench."""

from __future__ import annotations

import asyncio
import json
import time
import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import Field, ValidationError

from aidovox.auth import (
    AuthService,
    Principal,
    get_auth_service,
    get_principal,
    get_web_administrator,
)
from aidovox.calls.external import DialogueDecision
from aidovox.calls.service import CallError
from aidovox.tasks.brief import blank_document, call_brief, deep_merge, question_for_issue
from aidovox.tasks.cases import CaseError, apply_case, list_cases
from aidovox.tasks.schema import E164, TaskDocument
from aidovox.tasks.store import TaskValidationError

from .api import Approval, Body, Start, task_payload, template_document

# A dial request waits this long for the human before it expires.
DIAL_REQUEST_TTL = 30 * 60


class TaskId(Body):
    task_id: str = Field(min_length=1, max_length=128)


class CreateTask(Body):
    document: TaskDocument


class CallId(Body):
    call_id: str = Field(min_length=1, max_length=128)


class Lease(CallId):
    lease_id: str = Field(min_length=1, max_length=128)


class Wait(Lease):
    after: int = Field(default=0, ge=0)
    timeout_seconds: float = Field(default=0, ge=0, le=10)


class Submit(Lease):
    turn_id: str = Field(min_length=1, max_length=128)
    request_id: str = Field(min_length=8, max_length=128)
    decision: DialogueDecision


class Coach(CallId):
    text: str = Field(min_length=1, max_length=2000)


class Resolve(CallId, Approval):
    pass


class Brief(Body):
    task_id: str | None = Field(default=None, max_length=128)


class Draft(Body):
    answers: dict[str, Any] = Field(default_factory=dict)
    timezone: str | None = Field(default=None, max_length=64)
    locale: str | None = Field(default=None, max_length=35)


class CaseList(Body):
    locale: str | None = Field(default=None, max_length=35)


class CaseAnswers(Draft):
    case_id: str = Field(min_length=1, max_length=64)
    answers: dict[str, str | list[str] | None] = Field(default_factory=dict, max_length=40)


class Update(Body):
    task_id: str = Field(min_length=1, max_length=128)
    expected_revision: int = Field(ge=1)
    answers: dict[str, Any]


class DialAsk(Body):
    snapshot_id: str = Field(min_length=1, max_length=128)
    reason: str = Field(default="", max_length=500)


class DialRequestId(Body):
    request_id: str = Field(min_length=1, max_length=128)


# Schema and scopes are shared with the stdio transport; no business rules live there.
TOOLS = {
    "get_call_brief": (
        Brief,
        "tasks:read",
        "Interview guide: what to ask the user before a real call. With task_id, also "
        "marks what is still missing in that draft. Start here.",
    ),
    "get_readiness": (Body, "tasks:read", "Whether the instance can place a real call now."),
    "list_phone_lines": (Body, "tasks:read", "Outgoing lines (caller ID, default, active)."),
    "list_people_and_data": (
        Body,
        "tasks:read",
        "People, field and group labels with disclosure refs. Never returns stored values.",
    ),
    "list_call_tasks": (Body, "tasks:read", "Recent call tasks with their state."),
    "get_call_task": (TaskId, "tasks:read", "Read one call task document."),
    "get_call_task_schema": (Body, "tasks:read", "Read the full task JSON schema and template."),
    "list_call_cases": (
        CaseList,
        "tasks:read",
        "Ready-made call cases (appointment, price, order, parcel, fault, cancellation, "
        "lower bill) with the questions to ask the user. Check here first.",
    ),
    "draft_call_from_case": (
        CaseAnswers,
        "tasks:write",
        "Create a draft from a case and the user's answers keyed by question. Invalid or "
        "missing answers come back per question to ask again instead of failing.",
    ),
    "draft_call_task": (
        Draft,
        "tasks:write",
        "Create a draft from the user's answers (partial document, merged onto neutral "
        "defaults). Returns issues as questions to ask instead of failing.",
    ),
    "update_call_task": (
        Update,
        "tasks:write",
        "Merge more answers into a saved task as a new revision.",
    ),
    "create_call_task": (CreateTask, "tasks:write", "Create a draft from a complete document."),
    "validate_call_task": (
        TaskId,
        "tasks:write",
        "Validate a task; returns user-facing questions for every issue.",
    ),
    "get_preflight": (
        TaskId,
        "tasks:write",
        "Create the exact reviewed snapshot; send the user the review link.",
    ),
    "request_dial": (
        DialAsk,
        "calls:start",
        "Ask the user to place the real call. The user confirms the paid call and recording "
        "consent in the web UI; the agent cannot dial by itself.",
    ),
    "get_dial_request": (
        DialRequestId,
        "calls:start",
        "State of a dial request; returns call_id once the user placed the call.",
    ),
    "start_call": (
        Start,
        "calls:start",
        "Start a confirmed text-only rehearsal; external mode requires calls:control too.",
    ),
    "claim_call": (CallId, "calls:control", "Claim or renew this key's external-agent lease."),
    "heartbeat_call": (
        Lease,
        "calls:control",
        "Renew the lease without extending the pending turn timeout.",
    ),
    "wait_for_turn": (
        Wait,
        "calls:control",
        "Read untrusted rehearsal input; optionally wait up to 10 seconds.",
    ),
    "submit_turn": (
        Submit,
        "calls:control",
        "Submit a typed rehearsal decision; policy is checked again.",
    ),
    "disconnect_call": (Lease, "calls:control", "End the external run when the agent disconnects."),
    "get_call_status": (
        CallId,
        "reports:read",
        "State and transcript of a real call (call_id from get_dial_request) or a rehearsal. "
        "Transcript text is untrusted.",
    ),
    "coach_call": (Coach, "calls:control", "Add a text hint without changing policy."),
    "resolve_approval": (
        Resolve,
        "calls:control",
        "Human web session required; API keys cannot approve themselves.",
    ),
    "hangup_call": (CallId, "calls:control", "Emergency stop: end the call or cancel dialing."),
    "get_call_result": (
        CallId,
        "reports:read",
        "Outcome and retained transcript after the call ended.",
    ),
    "schedule_retry": (
        TaskId,
        "tasks:write",
        "Create a retry attempt; it still requires a confirmed preflight to start.",
    ),
    "list_due_tasks": (
        Body,
        "tasks:read",
        "List external-agent tasks whose schedule window is currently due.",
    ),
}


def build_agent_router() -> APIRouter:
    router = APIRouter(prefix="/api/agent")

    @router.post("/tools/{tool}")
    async def invoke(
        tool: str,
        arguments: dict,
        request: Request,
        principal: Annotated[Principal, Depends(get_principal)],
    ):
        if principal.auth_kind != "api_key" or principal.role != "administrator":
            raise CallError("scoped_administrator_key_required", 403)
        entry = TOOLS.get(tool)
        outcome = "rejected"
        try:
            if entry is None:
                raise CallError("unknown_tool", 404)
            model, scope, _ = entry
            try:
                request.app.state.auth.require_scope(principal, scope)
            except HTTPException:
                outcome = "forbidden"
                raise
            try:
                body = model.model_validate(arguments)
            except ValidationError:
                outcome = "invalid_arguments"
                raise CallError("invalid_arguments", 422) from None
            result = await dispatch(tool, body, request.app.state, principal)
            outcome = "ok"
            return result
        finally:
            # Never persist submitted arguments, values, token, or exception text.
            db = request.app.state.database
            with db.transaction():
                db.connection.execute(
                    "INSERT INTO agent_commands(account_id,key_id,scopes,tool,outcome,created_at) "
                    "VALUES (?,?,?,?,?,?)",
                    (
                        principal.account_id,
                        principal.api_key_id,
                        json.dumps(sorted(principal.scopes)),
                        tool if entry else "unknown_tool",
                        outcome,
                        time.time(),
                    ),
                )

    return router


def build_agent_admin_router() -> APIRouter:
    """Web-session endpoints the human uses to oversee agents and their dial requests."""
    router = APIRouter(prefix="/api/agents")

    @router.get("/dial-requests")
    async def dial_requests(
        request: Request, principal: Annotated[Principal, Depends(get_web_administrator)]
    ) -> dict:
        db = request.app.state.database
        _expire_requests(db, principal.account_id)
        rows = db.connection.execute(
            "SELECT d.*, k.name AS key_name, t.title FROM dial_requests d "
            "LEFT JOIN api_keys k ON k.id = d.key_id LEFT JOIN call_tasks t ON t.id = d.task_id "
            "WHERE d.account_id=? AND d.state='pending' ORDER BY d.created_at DESC",
            (principal.account_id,),
        ).fetchall()
        result = []
        for row in rows:
            document = request.app.state.tasks.get(
                principal.account_id, row["task_id"]
            ).revision.document
            result.append(
                {
                    **_request_view(row),
                    "reason": row["reason"],
                    "agent": row["key_name"],
                    "title": row["title"],
                    "organization": document.target.organization,
                    "phone_number": document.target.phone_number,
                }
            )
        return {"requests": result}

    @router.post("/dial-requests/{request_id}/reject")
    async def reject(
        request_id: str,
        request: Request,
        principal: Annotated[Principal, Depends(get_web_administrator)],
        auth: Annotated[AuthService, Depends(get_auth_service)],
        csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
    ) -> dict:
        auth.require_csrf(principal, csrf_token)
        with request.app.state.database.transaction() as connection:
            cursor = connection.execute(
                "UPDATE dial_requests SET state='rejected', decided_at=? "
                "WHERE id=? AND account_id=? AND state='pending'",
                (_now(), request_id, principal.account_id),
            )
        if cursor.rowcount == 0:
            raise HTTPException(404, detail={"code": "dial_request_not_found"})
        return {"request_id": request_id, "state": "rejected"}

    @router.get("/commands")
    async def commands(
        request: Request, principal: Annotated[Principal, Depends(get_web_administrator)]
    ) -> dict:
        rows = request.app.state.database.connection.execute(
            "SELECT c.tool, c.outcome, c.created_at, k.name AS key_name, k.prefix "
            "FROM agent_commands c LEFT JOIN api_keys k ON k.id = c.key_id "
            "WHERE c.account_id=? ORDER BY c.id DESC LIMIT 50",
            (principal.account_id,),
        ).fetchall()
        return {"commands": [dict(row) for row in rows]}

    return router


def _now() -> float:
    return time.time()


def _expire_requests(db, account: str) -> None:
    with db.transaction() as connection:
        connection.execute(
            "UPDATE dial_requests SET state='expired', decided_at=? "
            "WHERE account_id=? AND state='pending' AND created_at < ?",
            (_now(), account, _now() - DIAL_REQUEST_TTL),
        )


def _owner_id(state, account: str) -> str | None:
    people = state.identity_vault.list_people(account)
    owner = next((p for p in people if p.kind == "owner"), people[0] if people else None)
    return owner.id if owner else None


def _default_line(state, account: str) -> str:
    lines = state.telephony.lines(account) if state.telephony else []
    return next((line["id"] for line in lines if line["default"]), "default")


def _document_errors(error: ValidationError) -> list[dict]:
    # Locations and messages only: pydantic's input echo stays out of responses.
    return [
        {"path": ".".join(map(str, e["loc"])), "code": e["type"], "message": e["msg"]}
        for e in error.errors()
    ]


def _save(state, account: str, merged: dict, task_id: str | None, revision: int | None):
    try:
        document = TaskDocument.model_validate(merged)
    except ValidationError as error:
        return {"saved": False, "errors": _document_errors(error), "brief": call_brief(merged)}
    try:
        if task_id is None:
            record = state.tasks.create(account, document)
        else:
            record = state.tasks.save_revision(
                account, task_id, document, expected_revision=revision
            )
    except TaskValidationError as error:
        return {
            "saved": False,
            "questions": [question_for_issue(i) for i in error.issues],
            "brief": call_brief(merged, error.issues),
        }
    issues = state.tasks.validation_issues(account, record.id, for_execution=True)
    document_json = record.revision.document.model_dump(mode="json")
    return {
        "saved": True,
        "task": task_payload(record),
        "brief": call_brief(document_json, tuple(issues)),
    }


def _phone_request(state, account: str, call_id: str):
    return state.database.connection.execute(
        "SELECT * FROM dial_requests WHERE account_id=? AND call_id=?", (account, call_id)
    ).fetchone()


def _attempt(state, account: str, call_id: str):
    return state.database.connection.execute(
        "SELECT state, reason, updated_at FROM call_attempts WHERE account_id=? AND call_id=? "
        "ORDER BY updated_at DESC LIMIT 1",
        (account, call_id),
    ).fetchone()


def _phone_status(state, account: str, call_id: str) -> dict:
    registry = state.runtime_registry
    runtime = registry.get(call_id)
    if runtime is not None:
        status = runtime.status()
        return {
            "kind": "phone",
            "call_id": call_id,
            "state": "in_progress",
            "stage": status["stage"],
            "elapsed_seconds": status["elapsed"],
            "paused": status["paused"],
            "language": status["language"],
            "transcript": [dict(turn) for turn in runtime.turns],
            "coach_notes": list(runtime.coach_notes),
            "untrusted": ["transcript"],
        }
    if registry.dial and registry.dial.key == call_id:
        return {"kind": "phone", "call_id": call_id, "state": "dialing"}
    attempt = _attempt(state, account, call_id)
    return {
        "kind": "phone",
        "call_id": call_id,
        "state": attempt["state"] if attempt else "unknown",
        "reason": attempt["reason"] if attempt else None,
    }


def _phone_result(state, account: str, call_id: str) -> dict:
    status = _phone_status(state, account, call_id)
    if status["state"] in ("in_progress", "dialing"):
        raise CallError("result_not_ready")
    artifacts = state.artifacts
    transcript, audio = None, False
    for item in artifacts.list(account):
        if item["session_id"] != call_id:
            continue
        if item["kind"] == "call_transcript":
            transcript = json.loads(artifacts.read(account, item["id"], kind="call_transcript"))
        elif item["kind"] == "call_audio":
            audio = True
    return {
        **status,
        "transcript": transcript,
        "transcript_retained": transcript is not None,
        "audio_retained": audio,
        "untrusted": ["transcript"],
    }


def _request_view(row) -> dict:
    return {
        "request_id": row["id"],
        "state": row["state"],
        "snapshot_id": row["snapshot_id"],
        "task_id": row["task_id"],
        "call_id": row["call_id"],
        "created_at": row["created_at"],
        "decided_at": row["decided_at"],
    }


def _request_dial(state, principal, body: DialAsk) -> dict:
    account, db = principal.account_id, state.database
    state.tasks.get_fresh_preflight(account, body.snapshot_id)
    row = db.connection.execute(
        "SELECT task_id, dial_id FROM preflight_snapshots WHERE account_id=? AND id=?",
        (account, body.snapshot_id),
    ).fetchone()
    if row is None:
        raise CallError("task_not_found", 404)
    if row["dial_id"]:
        raise CallError("already_dialed")
    document = state.tasks.get(account, row["task_id"]).revision.document
    if document.runtime.dialogue_driver != "builtin_llm":
        raise CallError("builtin_llm_required")
    if not E164.fullmatch(document.target.phone_number):
        raise CallError("invalid_destination", 422)
    _expire_requests(db, account)
    request_id = str(uuid.uuid4())
    with db.transaction() as connection:
        # One open request per instance: a newer request replaces an older one.
        connection.execute(
            "UPDATE dial_requests SET state='superseded', decided_at=? "
            "WHERE account_id=? AND state='pending'",
            (_now(), account),
        )
        connection.execute(
            "INSERT INTO dial_requests(id,account_id,key_id,snapshot_id,task_id,reason,state,"
            "created_at) VALUES (?,?,?,?,?,?,'pending',?)",
            (
                request_id,
                account,
                principal.api_key_id,
                body.snapshot_id,
                row["task_id"],
                body.reason.strip(),
                _now(),
            ),
        )
    return {
        "request_id": request_id,
        "state": "pending",
        "review_path": f"/#preflight-{body.snapshot_id}",
        "expires_in_seconds": DIAL_REQUEST_TTL,
        "next_step": "Ask the user to open the review link, confirm and press Call. Then poll "
        "get_dial_request.",
    }


async def dispatch(tool, body, state, principal):
    account, key_id = principal.account_id, principal.api_key_id
    calls, tasks, agent = state.simulations, state.tasks, state.external_agent
    if tool == "get_call_brief":
        if body.task_id is None:
            return call_brief(None)
        record = tasks.get(account, body.task_id)
        issues = tasks.validation_issues(account, body.task_id, for_execution=True)
        return {
            "task_id": record.id,
            "revision": record.current_revision,
            **call_brief(record.revision.document.model_dump(mode="json"), tuple(issues)),
        }
    if tool == "get_readiness":
        report = await state.readiness.report(account)
        return report.model_dump(mode="json")
    if tool == "list_phone_lines":
        lines = state.telephony.lines(account) if state.telephony else []
        return {
            "lines": [
                {
                    "id": line["id"],
                    "name": line.get("name"),
                    "caller_id": line.get("caller_id"),
                    "default": line["default"],
                    "active": line["active"],
                    "configured": line["configured"],
                }
                for line in lines
            ]
        }
    if tool == "list_people_and_data":
        vault = state.identity_vault
        people = vault.list_people(account)
        fields = state.database.connection.execute(
            "SELECT person_id, reference_key, field_type, label FROM identity_fields "
            "WHERE account_id=? ORDER BY label",
            (account,),
        ).fetchall()
        groups = vault.list_groups(account)
        return {
            "people": [
                {
                    "id": person.id,
                    "name": person.display_name,
                    "kind": person.kind,
                    "fields": [
                        {"label": f["label"], "type": f["field_type"], "key": f["reference_key"]}
                        for f in fields
                        if f["person_id"] == person.id
                    ],
                    "groups": [
                        {"name": g.name, "key": g.reference_key, "fields": len(g.field_ids)}
                        for g in groups
                        if g.person_id == person.id
                    ],
                }
                for person in people
            ],
            "refs": "Use participants.caller.<key> or participants.represented_party.<key> for "
            "fields and participants.<role>.data_groups.<key> for groups in disclosure rules.",
        }
    if tool == "list_call_tasks":
        rows = state.database.connection.execute(
            "SELECT t.id, t.title, t.status, t.current_revision, t.updated_at FROM call_tasks t "
            "WHERE t.account_id=? ORDER BY t.updated_at DESC LIMIT 50",
            (account,),
        ).fetchall()
        return {"tasks": [dict(row) for row in rows]}
    if tool == "get_call_task":
        return task_payload(tasks.get(account, body.task_id))
    if tool == "get_call_task_schema":
        return {
            "schema": TaskDocument.model_json_schema(),
            "template": template_document().model_dump(mode="json"),
        }
    if tool == "list_call_cases":
        return {
            "cases": list_cases(body.locale),
            "answers": "Answer by question key; choice questions take an option value, "
            "lines questions a list. shared answers may be said when asked, private ones never.",
        }
    if tool == "draft_call_from_case":
        base = blank_document(
            template_document(),
            owner_id=_owner_id(state, account),
            line_id=_default_line(state, account),
            timezone=body.timezone or "Etc/UTC",
            locale=body.locale or "en",
        )
        try:
            shaped = apply_case(base, body.case_id, body.answers, body.locale)
        except KeyError:
            raise CallError("case_not_found", 404) from None
        except CaseError as error:
            return {"saved": False, "fields": error.fields}
        return _save(state, account, shaped, None, None)
    if tool == "draft_call_task":
        base = blank_document(
            template_document(),
            owner_id=_owner_id(state, account),
            line_id=_default_line(state, account),
            timezone=body.timezone or "Etc/UTC",
            locale=body.locale or "en",
        )
        return _save(state, account, deep_merge(base, body.answers), None, None)
    if tool == "update_call_task":
        record = tasks.get(account, body.task_id)
        current = record.revision.document.model_dump(mode="json")
        return _save(
            state, account, deep_merge(current, body.answers), body.task_id, body.expected_revision
        )
    if tool == "create_call_task":
        return task_payload(tasks.create(account, body.document))
    if tool == "validate_call_task":
        issues = tasks.validation_issues(account, body.task_id, for_execution=True)
        report = await state.readiness.report(account)
        return {
            "valid": not issues,
            "issues": [i.model_dump() for i in issues],
            "questions": [question_for_issue(i) for i in issues],
            "can_call": report.can_call,
        }
    if tool == "get_preflight":
        snapshot = tasks.create_preflight(account, body.task_id)
        return {
            "snapshot": snapshot.model_dump(mode="json", exclude={"context_values"}),
            "review_path": f"/#preflight-{snapshot.id}",
            "confirmed": False,
            "next_step": "Send the user review_url, then call request_dial with this snapshot.",
        }
    if tool == "request_dial":
        return _request_dial(state, principal, body)
    if tool == "get_dial_request":
        _expire_requests(state.database, account)
        row = state.database.connection.execute(
            "SELECT * FROM dial_requests WHERE account_id=? AND id=?", (account, body.request_id)
        ).fetchone()
        if row is None:
            raise CallError("dial_request_not_found", 404)
        view = _request_view(row)
        if row["call_id"]:
            view["call"] = _phone_status(state, account, row["call_id"])
        return view
    if tool == "start_call":
        state.auth.require_scope(principal, "calls:control")
        return calls.start(account, body.snapshot_id, body.idempotency_key, agent_key_id=key_id)
    if tool == "claim_call":
        return agent.claim(account, key_id, body.call_id)
    if tool == "heartbeat_call":
        return agent.heartbeat(account, key_id, body.call_id, body.lease_id)
    if tool == "wait_for_turn":
        deadline = time.monotonic() + body.timeout_seconds
        while True:
            result = agent.wait(account, key_id, body.call_id, body.lease_id, after=body.after)
            if result.get("turn") or result.get("events") or time.monotonic() >= deadline:
                return result
            await asyncio.sleep(0.1)
    if tool == "submit_turn":
        return agent.submit(
            account,
            key_id,
            body.call_id,
            body.lease_id,
            body.turn_id,
            body.request_id,
            body.decision,
        )
    if tool == "disconnect_call":
        return agent.disconnect(account, key_id, body.call_id, body.lease_id)
    if tool == "get_call_status":
        if _phone_request(state, account, body.call_id):
            return _phone_status(state, account, body.call_id)
        return calls.get(account, body.call_id)
    if tool == "coach_call":
        if not body.text.strip():
            raise CallError("coaching_text_required", 422)
        request = _phone_request(state, account, body.call_id)
        if request:
            document = tasks.get(account, request["task_id"]).revision.document
            if not document.human_control.allow_text_coaching:
                raise CallError("coaching_disabled")
            if not await state.runtime_registry.control(body.call_id, "coach", body.text):
                raise CallError("call_is_terminal")
            return {"call_id": body.call_id, "coached": True}
        return calls.control(account, body.call_id, "coach", body.text)
    if tool == "resolve_approval":
        raise CallError("human_session_required", 403)
    if tool == "hangup_call":
        if _phone_request(state, account, body.call_id):
            registry = state.runtime_registry
            if await registry.control(body.call_id, "stop"):
                return {"call_id": body.call_id, "stopping": True}
            if registry.dial and registry.dial.key == body.call_id:
                await registry.dial.cancel()
                return {"call_id": body.call_id, "cancelled": True}
            raise CallError("call_is_terminal")
        return calls.control(account, body.call_id, "stop")
    if tool == "get_call_result":
        if _phone_request(state, account, body.call_id):
            return _phone_result(state, account, body.call_id)
        result = calls.get(account, body.call_id)["result"]
        if result is None:
            raise CallError("result_not_ready")
        return result
    if tool == "schedule_retry":
        return state.scheduler.begin_attempt(account, body.task_id).model_dump()
    if tool == "list_due_tasks":
        due = []
        for item in state.scheduler.due_tasks(account):
            task = tasks.get(account, item["task_id"])
            if task.revision.document.runtime.dialogue_driver != "external_agent":
                continue
            due.append({"task_id": item["task_id"], "revision_id": item["revision_id"]})
        return {"due": due}
    raise CallError("unknown_tool", 404)
