from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request

from ..auth import AuthService, Principal, get_auth_service, get_web_administrator
from ..results.artifacts import FilePreferences


def build_artifacts_router() -> APIRouter:
    router = APIRouter(prefix="/api/artifacts", tags=["artifacts"])

    @router.get("/preferences")
    async def preferences(
        request: Request, principal: Annotated[Principal, Depends(get_web_administrator)]
    ) -> FilePreferences:
        return request.app.state.artifacts.preferences(principal.account_id)

    @router.put("/preferences")
    async def update_preferences(
        body: FilePreferences,
        request: Request,
        principal: Annotated[Principal, Depends(get_web_administrator)],
        auth: Annotated[AuthService, Depends(get_auth_service)],
        csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
    ) -> FilePreferences:
        auth.require_csrf(principal, csrf_token)
        request.app.state.artifacts.save_preferences(principal.account_id, body)
        return body

    @router.get("")
    async def list_artifacts(
        request: Request, principal: Annotated[Principal, Depends(get_web_administrator)]
    ) -> list[dict]:
        return request.app.state.artifacts.list(principal.account_id)

    @router.delete("/{artifact_id}", status_code=204)
    async def delete_artifact(
        artifact_id: str,
        request: Request,
        principal: Annotated[Principal, Depends(get_web_administrator)],
        auth: Annotated[AuthService, Depends(get_auth_service)],
        csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
    ) -> None:
        auth.require_csrf(principal, csrf_token)
        request.app.state.artifacts.delete(principal.account_id, artifact_id)

    return router
