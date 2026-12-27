from __future__ import annotations

import asyncio
import json
from contextlib import suppress
from typing import Annotated, Literal
from urllib.parse import urlsplit
from weakref import WeakValueDictionary

from fastapi import (
    APIRouter,
    Depends,
    Header,
    HTTPException,
    Request,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

from ..auth import AuthService, Principal, get_auth_service, get_web_administrator
from ..calls.dialogue import TaskDialogue
from ..calls.prompts import Prompts, load_prompts, shipped, store_prompts
from ..calls.rules import REQUIRED, shipped_rules
from ..calls.voice_runtime import LANGUAGE_NAMES, transcript_language, translate_line
from ..tasks.cases import with_case
from ..tasks.schema import TaskDocument
from ..tasks.store import TaskConflictError, TaskNotFoundError, TaskValidationError
from ..telephony.keypad import KeypadError
from ..telephony.runtime import DTMF_KEYS
from ..voice.turn_log import call_turns, saved_issues

# One second of 8 kHz PCM16 per microphone message is plenty.
MAX_MICROPHONE_CHUNK = 16_000
# Lines of a saved conversation translated at the same time.
TRANSLATION_WORKERS = 4


class ControlBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal[
        "pause", "resume", "stop", "coach", "language", "dtmf", "translate", "takeover", "live_text"
    ]
    text: str = ""


class SnapshotBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    snapshot_id: str | None = None
    recording_consent: bool = False


class TitleBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(max_length=200)


class TranslationBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    language: Literal["ru", "en", "es", "uk"]


def read_turns(request: Request, principal: Principal, artifact_id: str) -> list[dict]:
    return json.loads(
        request.app.state.artifacts.read(principal.account_id, artifact_id, kind="call_transcript")
    )


def saved_lines(request: Request, artifact_id: str, language: str) -> list[str] | None:
    row = request.app.state.database.connection.execute(
        "SELECT lines FROM transcript_translations WHERE artifact_id = ? AND language = ?",
        (artifact_id, language),
    ).fetchone()
    return json.loads(row["lines"]) if row else None


def translated(turns: list[dict], lines: list[str] | None, language: str) -> list[dict]:
    if lines is None:
        return turns
    return [
        {**turn, "translation": {"language": language, "text": line}} if line else turn
        for turn, line in zip(turns, lines, strict=True)
    ]


class PromptLanguage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    language: Literal["en", "ru"]


def prompt_settings(db, account_id: str) -> dict:
    settings = load_prompts(db, account_id)
    defaults = shipped(settings.text_language)
    return {
        "settings": settings,
        "defaults": defaults,
        "required": sorted(REQUIRED),
        # A text with rules may come from an interface in the other language.
        "shipped": {language: shipped_rules(language) for language in ("en", "ru")},
    }


async def translate_all(
    request: Request, principal: Principal, artifact_id: str, turns: list[dict], language: str
) -> list[str]:
    """Translate every line of a saved conversation and keep the result."""
    state = request.app.state
    prompts = load_prompts(state.database, principal.account_id)

    limit = asyncio.Semaphore(TRANSLATION_WORKERS)

    async def work(turn: dict) -> str:
        text = turn.get("text") or ""
        if not text.strip():
            return ""
        async with limit:
            return await translate_line(state.voice, principal.account_id, prompts, text, language)

    try:
        async with asyncio.TaskGroup() as group:
            tasks = [group.create_task(work(turn)) for turn in turns]
    except ExceptionGroup as failed:  # the first failure stops the rest
        raise failed.exceptions[0] from None
    lines = [task.result() for task in tasks]
    read_turns(request, principal, artifact_id)  # deleted meanwhile: nothing to keep
    with state.database.transaction() as connection:
        connection.execute(
            "INSERT OR REPLACE INTO transcript_translations VALUES (?, ?, ?)",
            (artifact_id, language, json.dumps(lines, ensure_ascii=False)),
        )
    return lines


def build_calls_router() -> APIRouter:
    router = APIRouter(prefix="/api/calls/runtime", tags=["calls"])
    # Kept only while a request holds its lock.
    translating: WeakValueDictionary[tuple[str, str], asyncio.Lock] = WeakValueDictionary()

    @router.get("/prompts")
    async def prompts(
        request: Request, principal: Annotated[Principal, Depends(get_web_administrator)]
    ):
        return prompt_settings(request.app.state.database, principal.account_id)

    @router.put("/prompts/language")
    async def update_prompt_language(
        body: PromptLanguage,
        request: Request,
        principal: Annotated[Principal, Depends(get_web_administrator)],
        auth: Annotated[AuthService, Depends(get_auth_service)],
        csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
    ):
        """Shipped texts follow the interface language; the user's own stay as written.

        The meaning is the same, so scenarios that were already checked stay checked.
        """
        auth.require_csrf(principal, csrf_token)
        db = request.app.state.database
        current = load_prompts(db, principal.account_id)
        if current.text_language != body.language:
            with db.transaction() as con:
                changed = current.model_copy(update={"text_language": body.language})
                store_prompts(con, principal.account_id, changed)
        return prompt_settings(db, principal.account_id)

    @router.put("/prompts")
    async def update_prompts(
        body: Prompts,
        request: Request,
        principal: Annotated[Principal, Depends(get_web_administrator)],
        auth: Annotated[AuthService, Depends(get_auth_service)],
        csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
    ):
        auth.require_csrf(principal, csrf_token)
        if body == load_prompts(request.app.state.database, principal.account_id):
            return body
        with request.app.state.database.transaction() as con:
            store_prompts(con, principal.account_id, body)
            con.execute(
                "UPDATE preflight_snapshots SET invalidated_at=CURRENT_TIMESTAMP WHERE "
                "account_id=? AND invalidated_at IS NULL",
                (principal.account_id,),
            )
        return load_prompts(request.app.state.database, principal.account_id)

    @router.post("/prompt-preview")
    async def preview(
        body: TaskDocument,
        request: Request,
        principal: Annotated[Principal, Depends(get_web_administrator)],
        auth: Annotated[AuthService, Depends(get_auth_service)],
        csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
    ):
        auth.require_csrf(principal, csrf_token)
        dialogue = TaskDialogue(
            body, load_prompts(request.app.state.database, principal.account_id)
        )
        code = body.conversation.language.primary_locale.lower().split("-")[0]
        lang = LANGUAGE_NAMES.get(code) or transcript_language(dialogue.greeting) or "English"
        return {
            "opening": dialogue.greeting,
            "prompt": dialogue.prompts.compose(
                dialogue.system_prompt,
                lang,
                request.app.state.voice.gender(principal.account_id),
            ),
        }

    @router.get("/history")
    async def call_history(
        request: Request,
        principal: Annotated[Principal, Depends(get_web_administrator)],
    ) -> list[dict]:
        artifacts = request.app.state.artifacts
        connection = request.app.state.database.connection
        grouped = {}
        tasks = dict(
            connection.execute(
                "SELECT id, title FROM call_tasks WHERE account_id = ?", (principal.account_id,)
            ).fetchall()
        )
        # Whom a call was made to: the scenario may have changed since. Calls saved without
        # their revision use the attempt that placed them, then the current one.
        called = {
            r["key"]: with_case(dict(r))
            for r in connection.execute(
                "SELECT COALESCE(a.session_id, a.id) AS key, "
                "json_extract(r.document, '$.target.organization') AS recipient, "
                "json_extract(r.document, '$.target.phone_number') AS phone, "
                "json_extract(r.document, '$.metadata.tags') AS tags "
                "FROM artifacts a JOIN call_tasks t ON t.id = a.task_id "
                "LEFT JOIN call_attempts c ON c.call_id = a.session_id "
                "AND c.task_id = a.task_id AND c.account_id = a.account_id "
                "JOIN task_revisions r ON r.task_id = t.id AND r.id = COALESCE("
                "a.revision_id, c.revision_id, (SELECT id FROM task_revisions "
                "WHERE task_id = t.id AND revision = t.current_revision)) "
                "WHERE a.account_id = ? AND t.account_id = a.account_id",
                (principal.account_id,),
            )
        }
        names = dict(
            connection.execute(
                "SELECT call_key, title FROM call_titles WHERE account_id = ?",
                (principal.account_id,),
            ).fetchall()
        )
        for item in artifacts.list(principal.account_id):
            if item["kind"] not in ("call_audio", "call_transcript", "call_result") or (
                item["expires_at"] is not None and item["expires_at"] <= artifacts.clock()
            ):
                continue
            key = item["session_id"] or item["id"]
            task, scenario = called.get(key, {}), tasks.get(item["task_id"])
            group = grouped.setdefault(
                key,
                {
                    **item,
                    "key": key,
                    "title": names.get(key) or scenario,
                    "scenario": scenario,
                    "recipient": task.get("recipient"),
                    "phone": task.get("phone"),
                    "case": task.get("case"),
                    "audio": None,
                    "transcript_id": None,
                    "outcome": None,
                },
            )
            if item["kind"] == "call_audio":
                group["audio"] = item
            elif item["kind"] == "call_result":
                try:
                    summary = json.loads(
                        artifacts.read(principal.account_id, item["id"], kind="call_result")
                    )
                except ValueError:  # expired or unreadable, including ArtifactError
                    continue
                group["outcome"] = {**summary, "id": item["id"]}
            else:
                group.update(item)
                group["transcript_id"] = item["id"]
        # Only the task's latest call offers a repeat.
        scheduler = request.app.state.scheduler
        advice = {}
        for group in grouped.values():
            task_id = group.get("task_id")
            if task_id and task_id not in advice:
                try:
                    advice[task_id] = scheduler.retry_advice(principal.account_id, task_id)
                except TaskNotFoundError:  # the task was deleted
                    advice[task_id] = None
            found = advice.get(task_id) if task_id else None
            group["retry"] = (
                found if found and found["call_id"] == group.get("session_id") else None
            )
        return list(grouped.values())

    @router.get("/audio/{artifact_id}")
    async def recording(
        artifact_id: str,
        request: Request,
        principal: Annotated[Principal, Depends(get_web_administrator)],
        download: bool = False,
    ):
        path = request.app.state.artifacts.readable_path(
            principal.account_id, artifact_id, kind="call_audio"
        )
        disposition = "attachment" if download else "inline"
        return FileResponse(
            path,
            media_type="audio/wav",
            headers={
                "Cache-Control": "private, no-store",
                "Content-Disposition": f'{disposition}; filename="aidovox-{artifact_id}.wav"',
            },
        )

    @router.get("/history/{artifact_id}")
    async def call_transcript(
        artifact_id: str,
        request: Request,
        principal: Annotated[Principal, Depends(get_web_administrator)],
        language: str = "",
    ) -> list[dict]:
        turns = read_turns(request, principal, artifact_id)
        return translated(turns, saved_lines(request, artifact_id, language), language)

    @router.post("/history/{artifact_id}/translation")
    async def translate_transcript(
        artifact_id: str,
        body: TranslationBody,
        request: Request,
        principal: Annotated[Principal, Depends(get_web_administrator)],
        auth: Annotated[AuthService, Depends(get_auth_service)],
        csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
    ) -> list[dict]:
        """Translate a saved conversation once; later requests read the saved lines."""
        auth.require_csrf(principal, csrf_token)
        turns = read_turns(request, principal, artifact_id)
        # A second request for the same text waits for the first and reads what it saved.
        lock = translating.setdefault((artifact_id, body.language), asyncio.Lock())
        async with lock:
            lines = saved_lines(request, artifact_id, body.language)
            if lines is None:
                lines = await translate_all(request, principal, artifact_id, turns, body.language)
        return translated(turns, lines, body.language)

    @router.put("/history/{key}/title")
    async def rename_call(
        key: str,
        body: TitleBody,
        request: Request,
        principal: Annotated[Principal, Depends(get_web_administrator)],
        auth: Annotated[AuthService, Depends(get_auth_service)],
        csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
    ) -> dict[str, str]:
        """Name a call in the history; an empty name brings the scenario's title back.

        Returns the name as it is stored.
        """
        auth.require_csrf(principal, csrf_token)
        title = " ".join(body.title.split())
        with request.app.state.database.transaction() as connection:
            known = connection.execute(
                "SELECT 1 FROM artifacts WHERE account_id = ? AND COALESCE(session_id, id) = ?",
                (principal.account_id, key),
            ).fetchone()
            if known is None:
                raise HTTPException(404, {"code": "call_not_found"})
            if title:
                connection.execute(
                    "INSERT OR REPLACE INTO call_titles VALUES (?, ?, ?)",
                    (principal.account_id, key, title),
                )
            else:
                connection.execute(
                    "DELETE FROM call_titles WHERE account_id = ? AND call_key = ?",
                    (principal.account_id, key),
                )
        return {"title": title}

    @router.get("")
    async def active_calls(
        request: Request,
        principal: Annotated[Principal, Depends(get_web_administrator)],
    ) -> dict:
        registry = request.app.state.runtime_registry
        coordinator = request.app.state.runtime_coordinator
        if coordinator and coordinator.account_id != principal.account_id:
            return {"calls": []}
        calls = []
        for key in registry.active_keys():
            runtime = registry.get(key)
            if runtime:
                calls.append(
                    {
                        "key": key,
                        # A deferred opening line appears among the turns once spoken.
                        "greeting": runtime.greeting if runtime.greet_on_answer else None,
                        "greeting_translation": runtime.translations.get(-1),
                        **runtime.status(),
                        "messages": runtime.transcript(),
                        "prompt": runtime.view_prompt(),
                        "last_request": runtime.last_request,
                        "notes": runtime.coach_notes,
                    }
                )
        result = {"calls": calls}
        if registry.dial:
            result["dial"] = {
                "id": registry.dial.key,
                "state": "connected" if registry.dial.connected else "dialing",
            }
        elif registry.last_dial:
            result["dial"] = registry.last_dial
        return result

    @router.get("/metrics")
    async def call_metrics(
        request: Request,
        principal: Annotated[Principal, Depends(get_web_administrator)],
        since: float = 0,
    ) -> dict:
        coordinator = request.app.state.runtime_coordinator
        if coordinator and coordinator.account_id != principal.account_id:
            return {"calls": [], "turns": []}
        return request.app.state.runtime_registry.metrics(since)

    @router.get("/timings/{key}")
    async def call_timings(
        key: str,
        request: Request,
        principal: Annotated[Principal, Depends(get_web_administrator)],
    ) -> list[dict]:
        """The response times of one finished call, newest first."""
        coordinator = request.app.state.runtime_coordinator
        if coordinator and coordinator.account_id != principal.account_id:
            return []
        return call_turns(request.app.state.database, key)

    @router.get("/issues")
    async def call_issues(
        request: Request,
        principal: Annotated[Principal, Depends(get_web_administrator)],
    ) -> dict[str, list[dict]]:
        """What went wrong in each finished call; calls that were not checked are absent."""
        coordinator = request.app.state.runtime_coordinator
        if coordinator and coordinator.account_id != principal.account_id:
            return {}
        return saved_issues(request.app.state.database)

    @router.get("/snapshot")
    async def get_snapshot(
        request: Request,
        principal: Annotated[Principal, Depends(get_web_administrator)],
    ) -> dict:
        coordinator = request.app.state.runtime_coordinator
        if coordinator is None:
            return {"snapshot_id": None, "explicit": False}
        return coordinator.current()

    @router.get("/snapshots")
    async def list_snapshots(
        request: Request,
        principal: Annotated[Principal, Depends(get_web_administrator)],
    ) -> dict:
        rows = request.app.state.database.connection.execute(
            "SELECT p.id, p.task_id, t.title, p.created_at, p.invalidated_at "
            "FROM preflight_snapshots p JOIN call_tasks t ON t.id = p.task_id "
            "WHERE p.account_id = ? AND p.confirmed_at IS NOT NULL "
            "ORDER BY p.created_at DESC LIMIT 50",
            (principal.account_id,),
        ).fetchall()
        return {
            "snapshots": [
                {
                    "id": row["id"],
                    "task_id": row["task_id"],
                    "title": row["title"],
                    "created_at": row["created_at"],
                    "invalidated": row["invalidated_at"] is not None,
                }
                for row in rows
            ]
        }

    @router.put("/snapshot")
    async def set_snapshot(
        body: SnapshotBody,
        request: Request,
        principal: Annotated[Principal, Depends(get_web_administrator)],
        auth: Annotated[AuthService, Depends(get_auth_service)],
        csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
    ) -> dict:
        auth.require_csrf(principal, csrf_token)
        coordinator = request.app.state.runtime_coordinator
        if coordinator is None:
            raise HTTPException(status_code=400, detail={"code": "runtime_disabled"})
        if coordinator.account_id != principal.account_id:
            raise HTTPException(403)
        chosen = body.snapshot_id or coordinator._latest_snapshot_id()
        if chosen is not None:
            try:
                request.app.state.tasks.get_fresh_preflight(principal.account_id, chosen)
            except (TaskNotFoundError, TaskConflictError, TaskValidationError) as error:
                raise HTTPException(
                    status_code=409, detail={"code": "snapshot_not_fresh"}
                ) from error
        if request.app.state.runtime_registry.busy:
            raise HTTPException(409, detail={"code": "call_active"})
        if chosen:
            row = request.app.state.database.connection.execute(
                "SELECT task_id FROM preflight_snapshots WHERE id=? AND account_id=? "
                "AND confirmed_at IS NOT NULL AND invalidated_at IS NULL",
                (chosen, principal.account_id),
            ).fetchone()
            if not row:
                raise HTTPException(409, detail={"code": "snapshot_not_fresh"})
            doc = request.app.state.tasks.get(
                principal.account_id, row["task_id"]
            ).revision.document
            tel = request.app.state.telephony
            if (
                doc.runtime.telephony_profile != "default" or tel.lines(principal.account_id)
            ) and not tel.activate(principal.account_id, doc.runtime.telephony_profile):
                raise HTTPException(409, detail={"code": "line_unavailable"})
        with request.app.state.database.transaction() as connection:
            connection.execute(
                "DELETE FROM runtime_selection WHERE account_id=?", (principal.account_id,)
            )
            if body.snapshot_id:
                connection.execute(
                    "INSERT INTO runtime_selection(account_id,snapshot_id) VALUES(?,?)",
                    (principal.account_id, body.snapshot_id),
                )
            if chosen:
                connection.execute(
                    "UPDATE preflight_snapshots SET recording_consent=? WHERE id=? AND "
                    "account_id=?",
                    (body.recording_consent, chosen, principal.account_id),
                )
        coordinator.set_snapshot(body.snapshot_id)
        return coordinator.current()

    @router.post("/{key}/control")
    async def control(
        key: str,
        body: ControlBody,
        request: Request,
        principal: Annotated[Principal, Depends(get_web_administrator)],
        auth: Annotated[AuthService, Depends(get_auth_service)],
        csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
    ) -> dict:
        auth.require_csrf(principal, csrf_token)
        coordinator = request.app.state.runtime_coordinator
        if coordinator and coordinator.account_id != principal.account_id:
            raise HTTPException(403)
        if body.action == "coach" and not body.text.strip():
            raise HTTPException(status_code=422, detail={"code": "text_required"})
        if body.action in {"takeover", "live_text"} and body.text not in {"on", "off"}:
            raise HTTPException(status_code=422, detail={"code": "invalid_switch"})
        if body.action == "translate" and body.text and body.text not in LANGUAGE_NAMES:
            raise HTTPException(status_code=422, detail={"code": "invalid_language"})
        if body.action == "dtmf":
            if not DTMF_KEYS.fullmatch(body.text):
                raise HTTPException(status_code=422, detail={"code": "invalid_dtmf"})
            runtime = request.app.state.runtime_registry.get(key)
            if runtime is not None and runtime.send_dtmf is None:
                raise HTTPException(status_code=409, detail={"code": "keypad_unavailable"})
        registry = request.app.state.runtime_registry
        if body.action == "takeover" and body.text == "on":
            # A takeover starts on the live connection that carries the microphone
            # ("takeover:on"), so its close can always hand the call back.
            runtime = registry.get(key)
            if runtime is None:
                raise HTTPException(status_code=404, detail={"code": "call_not_found"})
            if not runtime.takeover:
                raise HTTPException(status_code=409, detail={"code": "microphone_not_connected"})
            return {"key": key, "action": body.action}
        try:
            done = await registry.control(key, body.action, body.text)
        except KeypadError as error:
            detail = {"code": "dtmf_failed", "sent": error.sent, "uncertain": error.uncertain}
            raise HTTPException(502, detail) from None
        if not done:
            raise HTTPException(status_code=404, detail={"code": "call_not_found"})
        return {"key": key, "action": body.action}

    @router.websocket("/{key}/live")
    async def live(websocket: WebSocket, key: str) -> None:
        """Call audio for the operator; while taking over, the operator's microphone goes back."""
        app = websocket.app
        try:
            principal = app.state.auth.require_web_administrator(websocket)
        except HTTPException:
            await websocket.close(code=1008)
            return
        coordinator = app.state.runtime_coordinator
        runtime = app.state.runtime_registry.get(key)
        if (
            not same_origin(websocket)
            or (coordinator and coordinator.account_id != principal.account_id)
            or runtime is None
        ):
            await websocket.close(code=1008)
            return
        await websocket.accept()
        listener = runtime.listen()

        async def send() -> None:
            while (frame := await listener.get()) is not None:
                await websocket.send_bytes(frame)

        connection = object()  # this page's token as the takeover owner

        def hand_back(epoch: int | None) -> None:
            # Not awaited: a closing socket may cancel this handler, the release must
            # still happen. The takeover to end is fixed now, so a late hand-back never
            # ends the next one.
            if epoch is not None:
                runtime.spawn(runtime.hand_back(epoch))

        async def receive() -> None:
            while True:
                message = await websocket.receive()
                if message["type"] == "websocket.disconnect":
                    return
                # The page takes over once its microphone runs; the takeover belongs to
                # this connection, and another operator's is never taken.
                if message.get("text") == "takeover:on":
                    started = runtime.take_over(connection)
                    await websocket.send_text("takeover:on" if started else "takeover:busy")
                elif message.get("text") == "takeover:off":
                    hand_back(runtime.owned_takeover(connection))
                data = message.get("bytes")
                if data and len(data) <= MAX_MICROPHONE_CHUNK and runtime.mic_owner is connection:
                    runtime.speak_operator(data)

        tasks = [asyncio.create_task(send()), asyncio.create_task(receive())]
        try:
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for task in tasks:
                task.cancel()
            runtime.unlisten(listener)
            # A closed tab cannot hand back: release the takeover it held, or the call
            # would stay silent with nobody left to speak. Another operator's stays.
            hand_back(runtime.disconnect(connection))
            with suppress(RuntimeError, WebSocketDisconnect):
                await websocket.close()

    return router


def same_origin(websocket: WebSocket) -> bool:
    """Browsers always send Origin on WebSockets; a foreign page must not open one."""
    origin = websocket.headers.get("origin", "")
    return bool(origin) and urlsplit(origin).netloc == websocket.headers.get("host")
