from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request

from ..auth import AuthService, Principal, get_auth_service, get_web_administrator
from ..tasks.schema import StrictModel


class AttemptRequest(StrictModel):
    task_id: str


def build_attempts_router() -> APIRouter:
    router = APIRouter(prefix="/api/attempts", tags=["attempts"])

    @router.get("")
    async def list_attempts(
        request: Request, principal: Annotated[Principal, Depends(get_web_administrator)]
    ) -> list[dict]:
        return [
            item.model_dump()
            for item in request.app.state.scheduler.list_attempts(principal.account_id)
        ]

    @router.get("/due")
    async def due_attempts(
        request: Request, principal: Annotated[Principal, Depends(get_web_administrator)]
    ) -> list[dict]:
        return request.app.state.scheduler.due_tasks(principal.account_id)

    @router.post("", status_code=201)
    async def begin_attempt(
        payload: AttemptRequest,
        request: Request,
        principal: Annotated[Principal, Depends(get_web_administrator)],
        auth: Annotated[AuthService, Depends(get_auth_service)],
        csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
    ) -> dict:
        auth.require_csrf(principal, csrf_token)
        return request.app.state.scheduler.begin_attempt(
            principal.account_id, payload.task_id
        ).model_dump()

    @router.post("/dispatch")
    async def dispatch(
        request: Request,
        principal: Annotated[Principal, Depends(get_web_administrator)],
        auth: Annotated[AuthService, Depends(get_auth_service)],
        csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
    ) -> list[dict]:
        auth.require_csrf(principal, csrf_token)
        return [
            item.model_dump()
            for item in request.app.state.scheduler.dispatch_due(principal.account_id)
        ]

    @router.post("/{attempt_id}/cancel")
    async def cancel_attempt(
        attempt_id: str,
        request: Request,
        principal: Annotated[Principal, Depends(get_web_administrator)],
        auth: Annotated[AuthService, Depends(get_auth_service)],
        csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
    ) -> dict:
        auth.require_csrf(principal, csrf_token)
        return request.app.state.scheduler.cancel_attempt(
            principal.account_id, attempt_id
        ).model_dump()

    return router
