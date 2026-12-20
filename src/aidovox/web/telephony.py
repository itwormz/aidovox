from __future__ import annotations

from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import Field

from ..auth import AuthService, Principal, get_auth_service, get_web_administrator
from ..tasks.schema import StrictModel
from ..telephony.contracts import SipProfileWrite, TelnyxTokenWrite
from ..telephony.telnyx import TelnyxError


class TelnyxSelection(StrictModel):
    caller_id: str | None = Field(default=None, max_length=64)
    outbound_profile_id: str | None = Field(default=None, max_length=128)


def build_telephony_router() -> APIRouter:
    router = APIRouter(prefix="/api/telephony", tags=["telephony"])

    @router.get("/lines")
    async def lines(
        request: Request, principal: Annotated[Principal, Depends(get_web_administrator)]
    ):
        return request.app.state.telephony.lines(principal.account_id)

    @router.post("/lines/{line_id}/default")
    async def default_line(
        line_id: str,
        request: Request,
        principal: Annotated[Principal, Depends(get_web_administrator)],
        auth: Annotated[AuthService, Depends(get_auth_service)],
        csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
    ):
        auth.require_csrf(principal, csrf_token)
        if request.app.state.runtime_registry.busy:
            raise HTTPException(409, detail={"code": "call_active"})
        if not request.app.state.telephony.activate(
            principal.account_id, line_id, make_default=True
        ):
            raise HTTPException(409, detail={"code": "line_unavailable"})
        return {"ok": True}

    @router.get("/profile")
    async def profile(
        request: Request, principal: Annotated[Principal, Depends(get_web_administrator)]
    ) -> dict:
        return request.app.state.telephony.get_profile(principal.account_id).model_dump()

    @router.put("/profile")
    async def save_profile(
        payload: SipProfileWrite,
        request: Request,
        principal: Annotated[Principal, Depends(get_web_administrator)],
        auth: Annotated[AuthService, Depends(get_auth_service)],
        csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
    ) -> dict:
        auth.require_csrf(principal, csrf_token)
        if request.app.state.runtime_registry.busy:
            raise HTTPException(409, detail={"code": "call_active"})
        return request.app.state.telephony.save_profile(principal.account_id, payload).model_dump()

    @router.delete("/profile", status_code=204)
    async def delete_profile(
        request: Request,
        principal: Annotated[Principal, Depends(get_web_administrator)],
        auth: Annotated[AuthService, Depends(get_auth_service)],
        csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
    ) -> None:
        auth.require_csrf(principal, csrf_token)
        if request.app.state.runtime_registry.busy:
            raise HTTPException(409, detail={"code": "call_active"})
        request.app.state.telephony.delete_profile(principal.account_id)

    @router.get("/registration")
    async def registration(
        request: Request, principal: Annotated[Principal, Depends(get_web_administrator)]
    ) -> dict:
        status = await request.app.state.telephony.registration_status(principal.account_id)
        return status.model_dump()

    @router.get("/status")
    async def telephony_status(
        request: Request, principal: Annotated[Principal, Depends(get_web_administrator)]
    ) -> dict:
        telephony = request.app.state.telephony
        profile = telephony.get_profile(principal.account_id)
        registration = await telephony.registration_status(principal.account_id)
        return {
            "telnyx": {"configured": telephony.telnyx_configured()},
            "sip": {
                "configured": bool(profile.host),
                "host": profile.host,
                "registration": registration.state,
            },
        }

    @router.get("/telnyx")
    async def telnyx_report(
        request: Request, principal: Annotated[Principal, Depends(get_web_administrator)]
    ) -> dict:
        report = await request.app.state.telephony.telnyx_report()
        return report.model_dump()

    @router.put("/telnyx")
    async def save_telnyx(
        payload: TelnyxTokenWrite,
        request: Request,
        principal: Annotated[Principal, Depends(get_web_administrator)],
        auth: Annotated[AuthService, Depends(get_auth_service)],
        csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
    ) -> dict:
        auth.require_csrf(principal, csrf_token)
        request.app.state.telephony.save_telnyx_token(payload.token.strip())
        report = await request.app.state.telephony.telnyx_report()
        return report.model_dump()

    @router.delete("/telnyx", status_code=204)
    async def clear_telnyx(
        request: Request,
        principal: Annotated[Principal, Depends(get_web_administrator)],
        auth: Annotated[AuthService, Depends(get_auth_service)],
        csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
    ) -> None:
        auth.require_csrf(principal, csrf_token)
        request.app.state.telephony.clear_telnyx_token()

    @router.post("/telnyx/provision/preview")
    async def telnyx_preview(
        selection: TelnyxSelection,
        request: Request,
        principal: Annotated[Principal, Depends(get_web_administrator)],
        auth: Annotated[AuthService, Depends(get_auth_service)],
        csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
    ) -> dict:
        auth.require_csrf(principal, csrf_token)
        try:
            plan = await request.app.state.telephony.telnyx_plan(
                selection.caller_id, selection.outbound_profile_id
            )
        except httpx.HTTPError as error:
            raise HTTPException(502, detail={"code": "telnyx_unreachable"}) from error
        except TelnyxError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        return plan.model_dump()

    @router.post("/telnyx/provision")
    async def telnyx_provision(
        selection: TelnyxSelection,
        request: Request,
        principal: Annotated[Principal, Depends(get_web_administrator)],
        auth: Annotated[AuthService, Depends(get_auth_service)],
        csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
    ) -> dict:
        auth.require_csrf(principal, csrf_token)
        if request.app.state.runtime_registry.busy:
            raise HTTPException(409, detail={"code": "call_active"})
        request.app.state.runtime_registry.reserved = True
        try:
            profile = await request.app.state.telephony.telnyx_provision(
                principal.account_id, selection.caller_id, selection.outbound_profile_id
            )
        except httpx.HTTPError as error:
            raise HTTPException(502, detail={"code": "telnyx_unreachable"}) from error
        except TelnyxError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        finally:
            request.app.state.runtime_registry.reserved = False
        return profile.model_dump()

    return router
