"""One explicit, reviewed outbound call per preflight. No automatic redial."""

import asyncio
import os
import re
import time
import uuid
from contextlib import suppress
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, ConfigDict

from ..auth import AuthService, Principal, get_auth_service, get_web_administrator
from ..calls.scheduler import evaluate_schedule
from ..tasks.schema import E164
from ..tasks.store import TaskConflictError, TaskNotFoundError, TaskValidationError
from ..telephony.ami import AmiError


class DialRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    snapshot_id: str
    line_id: str
    destination: str
    confirm_paid_call: Literal[True]


def denied(code):
    raise HTTPException(409, detail={"code": code})


def review(state, account, body):
    coordinator = state.runtime_coordinator
    if not coordinator or not state.runtime_server:
        denied("runtime_disabled")
    if coordinator.account_id != account:
        raise HTTPException(403)
    if coordinator.snapshot_id != body.snapshot_id:
        denied("snapshot_not_fresh")
    try:
        state.tasks.get_fresh_preflight(account, body.snapshot_id)
    except (TaskNotFoundError, TaskConflictError, TaskValidationError):
        denied("snapshot_not_fresh")
    row = state.database.connection.execute(
        "SELECT task_id,dial_id FROM preflight_snapshots "
        "WHERE account_id=? AND id=? AND confirmed_at IS NOT NULL",
        (account, body.snapshot_id),
    ).fetchone()
    if not row:
        denied("snapshot_not_fresh")
    if row["dial_id"]:
        denied("already_dialed")
    doc = state.tasks.get(account, row["task_id"]).revision.document
    if (
        doc.runtime.dialogue_driver != "builtin_llm"
        or not E164.fullmatch(doc.target.phone_number)
        or doc.target.phone_number != body.destination
    ):
        denied("snapshot_not_fresh")
    if evaluate_schedule(doc.schedule, datetime.now(UTC)).state != "due":
        denied("outside_schedule")
    profile = doc.runtime.telephony_profile
    line = next(
        (
            x
            for x in state.telephony.lines(account)
            if x["id"] == body.line_id
            and x["active"]
            and x["configured"]
            and (profile == x["id"] or (profile == "default" and x["default"]))
        ),
        None,
    )
    if not line:
        denied("line_unavailable")
    endpoint = state.telephony.endpoint(account)
    if not re.fullmatch(r"[\w.-]+", endpoint) or not re.fullmatch(
        r"\+?[0-9]{1,20}", line["caller_id"]
    ):
        denied("invalid_line")
    return row["task_id"], endpoint, line["caller_id"]


def audio_address(state):
    settings = state.settings
    host = os.environ.get("AIDOVOX_AUDIOSOCKET_HOST")
    if not host:
        host = "core" if state.telephony.managed_dir else settings.runtime_host
        if host == "0.0.0.0":
            host = "127.0.0.1"
    if not re.fullmatch(r"[a-zA-Z0-9.-]+", host):
        denied("runtime_disabled")
    return f"{host}:{settings.runtime_port}"


class Dial:
    def __init__(self, state, account, attempt):
        self.state = state
        self.account = account
        self.attempt = attempt
        self.key = uuid.uuid4().hex
        self.connected = False
        self.cancelled = False
        self.done = asyncio.Event()
        self.task: asyncio.Task | None = None

    def start(self, channel, caller, address):
        self.task = asyncio.create_task(self.originate(channel, caller, address))

    async def abort(self):
        """Stop originating (server shutdown) and record the attempt as failed."""
        if self.task is not None:
            self.task.cancel()
            with suppress(asyncio.CancelledError):
                await self.task
        self.end("failed")

    def end(self, status, outcome=""):
        """Record the attempt; a connected call's reason is its outcome."""
        if self.done.is_set():
            return
        self.done.set()
        registry = self.state.runtime_registry
        registry.dial = None
        registry.closed_dials.append(self.key)
        scheduler = self.state.scheduler
        attempt = scheduler.finish_attempt(
            self.account,
            self.attempt,
            state=status,
            call_id=self.key,
            reason=outcome or "outbound_" + status,
        )
        registry.last_dial = {
            "id": self.key,
            "state": status,
            "outcome": outcome,
            "task_id": attempt.task_id,
            "retry": scheduler.retry_advice(self.account, attempt.task_id),
        }

    async def originate(self, channel, caller, address):
        try:
            client = self.state.telephony._ami()
            client.timeout = 35
            response = await client.action(
                "Originate",
                Channel=channel,
                Application="AudioSocket",
                Data=f"{uuid.UUID(self.key)},{address}",
                CallerID=caller,
                ChannelId=self.key,
                Timeout="25000",
                Async="false",
            )
            if response.get("Response") == "Success":
                # Asterisk acknowledges answer before AudioSocket connects.
                with suppress(TimeoutError):
                    await asyncio.wait_for(self.done.wait(), 6)
        except (AmiError, OSError, TimeoutError):
            pass
        finally:
            if not self.connected:
                self.end("cancelled" if self.cancelled else "failed")

    async def cancel(self):
        self.cancelled = True
        for _ in range(10):
            if self.done.is_set():
                return
            runtime = self.state.runtime_registry.get(self.key)
            if runtime:
                runtime.stop()
                return
            # Only hang up a channel with this Originate's exact ChannelId.
            output = await self.state.telephony._ami().command("core show channels concise")
            for line in "\n".join(output).splitlines():
                columns = line.split("!")
                if columns[-1].strip() == self.key and columns[0].startswith("PJSIP/"):
                    await self.state.telephony.hangup(columns[0])
                    self.end("cancelled")
                    return
            await asyncio.sleep(0.2)
        if not self.done.is_set():
            denied("cancel_pending")


def build_dial_router():
    router = APIRouter(prefix="/api/calls/runtime", tags=["calls"])

    @router.post("/dial", status_code=202)
    async def dial(
        body: DialRequest,
        request: Request,
        principal: Annotated[Principal, Depends(get_web_administrator)],
        auth: Annotated[AuthService, Depends(get_auth_service)],
        csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
    ):
        auth.require_csrf(principal, csrf_token)
        account = principal.account_id
        state = request.app.state
        reg = state.runtime_registry
        if reg.busy or state.setting_up:
            denied("call_active")
        review(state, account, body)
        address = audio_address(state)
        reg.reserved = True
        try:
            for i in range(12):
                report = await state.readiness.report(account)
                if report.can_call:
                    break
                if any(
                    c.component in ("voice", "tts", "stt", "llm")
                    and c.state not in ("ready", "active")
                    for c in report.components
                ):
                    denied("models_not_ready")
                if not state.telephony.managed_dir or i == 11:
                    denied("sip_not_ready")
                await asyncio.sleep(1)
            task_id, endpoint, caller = review(state, account, body)
            attempt = state.scheduler.begin_attempt(account, task_id)
            if attempt.state != "due":
                denied("attempt_blocked")
            outgoing = Dial(state, account, attempt.id)
            with state.database.transaction() as con:
                con.execute(
                    "UPDATE preflight_snapshots SET dial_id=? WHERE id=? AND account_id=?",
                    (outgoing.key, body.snapshot_id, account),
                )
                # A human dialing this snapshot answers the agent's pending request.
                con.execute(
                    "UPDATE dial_requests SET state='dialing', call_id=?, decided_at=? "
                    "WHERE account_id=? AND snapshot_id=? AND state='pending'",
                    (outgoing.key, time.time(), account, body.snapshot_id),
                )
            state.scheduler.finish_attempt(
                account, attempt.id, state="dialing", call_id=outgoing.key
            )
            reg.dial = outgoing
            outgoing.start(f"PJSIP/{body.destination}@{endpoint}", caller, address)
            return {"id": outgoing.key, "state": "dialing"}
        finally:
            reg.reserved = False

    @router.post("/dial/{key}/cancel")
    async def cancel(
        key: str,
        request: Request,
        principal: Annotated[Principal, Depends(get_web_administrator)],
        auth: Annotated[AuthService, Depends(get_auth_service)],
        csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
    ):
        auth.require_csrf(principal, csrf_token)
        outgoing = request.app.state.runtime_registry.dial
        if not outgoing or outgoing.key != key or outgoing.account != principal.account_id:
            raise HTTPException(404)
        try:
            await outgoing.cancel()
        except (AmiError, OSError):
            denied("cancel_pending")
        return {"ok": True}

    return router
