"""Balances of the accounts that calls are paid from. Administrator's browser only."""

from __future__ import annotations

from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Request

from ..auth import AuthService, Principal, get_auth_service, get_web_administrator
from ..voice.balances import BalanceError, BalanceService, BalanceSettings

Admin = Annotated[Principal, Depends(get_web_administrator)]
Auth = Annotated[AuthService, Depends(get_auth_service)]
Csrf = Annotated[str | None, Header(alias="X-CSRF-Token")]


def build_balances_router() -> APIRouter:
    router = APIRouter(prefix="/api/balances", tags=["balances"])

    def service(request: Request) -> BalanceService:
        return request.app.state.balances

    async def listing(request: Request, principal: Principal, refresh: bool = False) -> dict:
        views = await service(request).report(principal.account_id, refresh=refresh)
        return {"balances": [view.model_dump() for view in views]}

    @router.get("")
    async def balances(request: Request, principal: Admin, refresh: bool = False) -> dict:
        return await listing(request, principal, refresh)

    @router.put("/{source}")
    async def update(
        source: str,
        payload: BalanceSettings,
        request: Request,
        principal: Admin,
        auth: Auth,
        csrf: Csrf = None,
    ) -> dict:
        auth.require_csrf(principal, csrf)
        try:
            await service(request).update(principal.account_id, source, payload)
        except BalanceError as error:
            raise HTTPException(404 if str(error) == "not_found" else 422, str(error)) from error
        except httpx.HTTPError as error:
            raise HTTPException(502, "provider_unreachable") from error
        return await listing(request, principal)

    return router
