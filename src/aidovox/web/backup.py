"""Settings → Storage → Backup: download a sealed copy, stage a restore, restart into it.

Only an administrator's browser session may use these routes; agent API keys never can.
"""

from __future__ import annotations

import asyncio
import os
import signal
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated
from urllib.parse import unquote

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from starlette.background import BackgroundTask

from ..auth import AuthService, Principal, get_auth_service, get_web_administrator
from ..storage.backup import (
    MAX_ARCHIVE,
    WORK,
    BackupError,
    cancel_restore,
    pending_restore,
    stage_restore,
    write_backup,
)
from ..storage.filesystem import ensure_private_directory


class BackupRequest(BaseModel):
    password: str = Field(min_length=8, max_length=1024)


def _admin(
    principal: Annotated[Principal, Depends(get_web_administrator)],
    auth: Annotated[AuthService, Depends(get_auth_service)],
    csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> Principal:
    auth.require_csrf(principal, csrf_token)
    return principal


def _quiet(request: Request) -> None:
    if request.app.state.runtime_registry.busy:
        raise HTTPException(409, "A call is in progress")


def _stop_soon() -> None:
    """A graceful stop after the response is sent. Docker's restart policy (or the operator)
    starts the app again, and the staged data moves into place before the database opens."""
    asyncio.get_running_loop().call_later(0.5, os.kill, os.getpid(), signal.SIGTERM)


def build_backup_router() -> APIRouter:
    router = APIRouter(prefix="/api/backup")

    @router.post("")
    async def download(
        body: BackupRequest, request: Request, _: Annotated[Principal, Depends(_admin)]
    ):
        settings = request.app.state.settings
        work = settings.data_dir / WORK
        ensure_private_directory(work)
        handle, name = tempfile.mkstemp(dir=work, suffix=".avbk")
        try:
            with os.fdopen(handle, "wb") as target:
                await asyncio.to_thread(
                    write_backup, settings.data_dir, settings.database_path, body.password, target
                )
        except BackupError as error:
            Path(name).unlink(missing_ok=True)
            raise HTTPException(422, str(error)) from error
        stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M")
        return FileResponse(
            name,
            media_type="application/octet-stream",
            filename=f"aidovox-backup-{stamp}.avbk",
            background=BackgroundTask(Path(name).unlink, missing_ok=True),
        )

    @router.get("/restore")
    async def staged(request: Request, _: Annotated[Principal, Depends(get_web_administrator)]):
        return {"pending": pending_restore(request.app.state.settings.data_dir)}

    @router.post("/restore")
    async def upload(
        request: Request,
        _: Annotated[Principal, Depends(_admin)],
        password: Annotated[str, Header(alias="X-Backup-Password")],
    ):
        _quiet(request)
        settings = request.app.state.settings
        work = settings.data_dir / WORK
        ensure_private_directory(work)
        with tempfile.TemporaryFile(dir=work) as received:
            size = 0
            async for chunk in request.stream():
                size += len(chunk)
                if size > MAX_ARCHIVE:
                    raise HTTPException(413, "The backup is too large")
                received.write(chunk)
            received.seek(0)
            try:
                manifest = await asyncio.to_thread(
                    stage_restore, settings.data_dir, received, unquote(password)
                )
            except BackupError as error:
                raise HTTPException(422, str(error)) from error
        return {"pending": manifest}

    @router.delete("/restore")
    async def cancel(request: Request, _: Annotated[Principal, Depends(_admin)]):
        cancel_restore(request.app.state.settings.data_dir)
        return {"pending": None}

    @router.post("/restore/apply", status_code=202)
    async def apply(request: Request, _: Annotated[Principal, Depends(_admin)]):
        _quiet(request)
        if pending_restore(request.app.state.settings.data_dir) is None:
            raise HTTPException(409, "No backup is waiting to be restored")
        _stop_soon()
        return {"restarting": True}

    return router
