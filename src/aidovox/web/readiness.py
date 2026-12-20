from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from ..auth import Principal, get_principal


def build_readiness_router() -> APIRouter:
    router = APIRouter(prefix="/api/readiness", tags=["readiness"])

    @router.get("")
    async def readiness(
        request: Request, principal: Annotated[Principal, Depends(get_principal)]
    ) -> dict:
        report = await request.app.state.readiness.report(principal.account_id)
        enabled = request.app.state.runtime_server is not None
        return {
            **report.model_dump(),
            "runtime_enabled": enabled,
            "can_call": enabled and report.can_call,
        }

    return router
