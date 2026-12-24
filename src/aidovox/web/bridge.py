"""The WebSocket of the tab that carries requests to models on the operator's computer."""

from __future__ import annotations

import asyncio
import json
from contextlib import suppress

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect

from ..voice.bridge import BridgeLink
from .calls import same_origin

SESSION_CHECK_SECONDS = 60
BUSY = 4009  # another computer is connected; the page tries again later


def build_bridge_router() -> APIRouter:
    router = APIRouter(prefix="/api/bridge", tags=["voice"])

    @router.websocket("")
    async def bridge(websocket: WebSocket) -> None:
        state = websocket.app.state
        try:
            principal = state.auth.require_web_administrator(websocket)
        except HTTPException:
            await websocket.close(code=1008)
            return
        if not same_origin(websocket):
            await websocket.close(code=1008)
            return
        await websocket.accept()
        link = state.bridge.connect(principal.account_id, principal.session_id)
        if link is None:
            await websocket.close(code=BUSY)
            return

        async def send() -> None:
            await websocket.send_json({"ready": True})
            while (message := await link.outbox.get()) is not None:
                await websocket.send_json(message)

        async def watch_session() -> None:
            """Signing out or revoking the session ends the bridge too."""
            while True:
                await asyncio.sleep(SESSION_CHECK_SECONDS)
                try:
                    state.auth.require_web_administrator(websocket)
                except HTTPException:
                    return

        jobs = (send(), receive(websocket, link), watch_session())
        tasks = [asyncio.create_task(job) for job in jobs]
        try:
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        finally:
            state.bridge.disconnect(principal.account_id, link)
            for task in tasks:
                if not task.cancel() and not task.cancelled():
                    task.exception()  # a closed socket while sending is an ordinary end
            with suppress(RuntimeError, WebSocketDisconnect):
                await websocket.close()

    return router


async def receive(websocket: WebSocket, link: BridgeLink) -> None:
    """Text carries the status and the end of an answer, bytes carry its body."""
    while True:
        message = await websocket.receive()
        if message["type"] == "websocket.disconnect":
            return
        if data := message.get("bytes"):
            link.answer(int.from_bytes(data[:4], "big"), "chunk", data[4:])
            continue
        try:
            answer = json.loads(message.get("text") or "")
            number = int(answer["id"])
            if "status" in answer:
                head = {"status": int(answer["status"]), "type": str(answer.get("type") or "")}
                link.answer(number, "head", head)
            else:
                link.answer(number, "error" if answer.get("error") else "end")
        except (ValueError, KeyError, TypeError):
            return  # not our page: end the connection
