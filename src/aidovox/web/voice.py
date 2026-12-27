from __future__ import annotations

import base64
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from ..auth import AuthService, Principal, get_auth_service, get_web_administrator
from ..calls.prompts import DEFAULTS
from ..calls.voice_runtime import samples_from_pcm
from ..telephony.runtime import DEFAULT_TTS_RATE, pcm16_to_wav
from ..voice.adapters import OpenAICompatibleAdapter
from ..voice.contracts import (
    Component,
    ComponentProfileView,
    ComponentProfileWrite,
    LoopbackRequest,
    StatusContext,
)
from ..voice.voices import CATALOG


class VoiceSample(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, str_min_length=1)
    model_id: str = Field(max_length=128)
    voice: str = Field(max_length=64)
    language: Literal["ru", "en", "es", "uk"] = "en"


class OpenRouterSetup(BaseModel):
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, str_min_length=1, str_max_length=128
    )
    token: str = Field(max_length=4096, repr=False)
    stt: str
    llm: str
    tts: str
    voice: str = Field(max_length=64)
    confirm_paid_tests: Literal[True]


def ensure_idle(state) -> None:
    if state.runtime_registry.busy:
        raise HTTPException(409, detail={"code": "call_active"})
    if state.setting_up:
        raise HTTPException(409, detail={"code": "model_check_running"})


def build_voice_router() -> APIRouter:
    router = APIRouter(prefix="/api/voice", tags=["voice"])

    @router.post("/openrouter")
    async def openrouter(
        body: OpenRouterSetup,
        request: Request,
        principal: Annotated[Principal, Depends(get_web_administrator)],
        auth: Annotated[AuthService, Depends(get_auth_service)],
        csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
    ):
        auth.require_csrf(principal, csrf_token)
        state = request.app.state
        account = principal.account_id
        ensure_idle(state)
        state.setting_up = True
        try:
            configs = {}
            results = {}
            for component in ("stt", "llm", "tts"):
                config = ComponentProfileWrite(
                    source_kind="external_endpoint",
                    adapter="openai_compatible",
                    model_id=getattr(body, component),
                    base_url="https://openrouter.ai/api/v1",
                    voice=body.voice if component == "tts" else None,
                    timeout_seconds=60,
                    token=body.token,
                )
                profile = ComponentProfileView(
                    component=component, **config.model_dump(exclude={"token"})
                )
                probe = await OpenAICompatibleAdapter(component, profile, body.token).probe()
                if not probe.health.ok:
                    return {"ok": False, "component": component, "error": probe.health.code}
                configs[component] = config
                results[component] = probe
            if state.runtime_registry.busy:
                raise HTTPException(409, detail={"code": "call_active"})
            state.tasks.invalidate_preflights(account)
            for component, config in configs.items():
                state.voice.save_profile(account, component, config)
                state.voice.record_probe(account, component, results[component])
                state.voice.activate_profile(account, component)
            return {"ok": True}
        finally:
            state.setting_up = False

    @router.get("/status")
    async def status(
        request: Request,
        principal: Annotated[Principal, Depends(get_web_administrator)],
        context: StatusContext = "synthetic_test",
    ) -> dict:
        return request.app.state.voice.status(principal.account_id, context).model_dump()

    @router.get("/voices")
    async def voices(
        _: Annotated[Principal, Depends(get_web_administrator)],
    ) -> dict[str, dict[str, list[str]]]:
        return CATALOG

    @router.post("/voices/sample")
    async def sample(
        body: VoiceSample,
        request: Request,
        principal: Annotated[Principal, Depends(get_web_administrator)],
        auth: Annotated[AuthService, Depends(get_auth_service)],
        csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
    ) -> dict[str, str]:
        """A short greeting in the chosen voice; a cloud service may bill it."""
        auth.require_csrf(principal, csrf_token)
        ensure_idle(request.app.state)
        pcm = await request.app.state.voice.sample(
            principal.account_id, body.model_id, body.voice, DEFAULTS.greeting(body.language)
        )
        wav = pcm16_to_wav(samples_from_pcm(pcm), DEFAULT_TTS_RATE)
        return {"audio_base64": base64.b64encode(wav).decode()}

    @router.get("/profiles")
    async def profiles(
        request: Request, principal: Annotated[Principal, Depends(get_web_administrator)]
    ) -> list[dict]:
        profiles = request.app.state.voice.list_profiles(principal.account_id)
        return [view.model_dump() for view in profiles]

    @router.put("/profiles/{component}")
    async def save_profile(
        component: Component,
        payload: ComponentProfileWrite,
        request: Request,
        principal: Annotated[Principal, Depends(get_web_administrator)],
        auth: Annotated[AuthService, Depends(get_auth_service)],
        csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
    ) -> dict:
        auth.require_csrf(principal, csrf_token)
        ensure_idle(request.app.state)
        return request.app.state.voice.save_profile(
            principal.account_id, component, payload
        ).model_dump()

    @router.post("/profiles/{component}/test")
    async def test_profile(
        component: Component,
        request: Request,
        principal: Annotated[Principal, Depends(get_web_administrator)],
        auth: Annotated[AuthService, Depends(get_auth_service)],
        csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
    ) -> dict:
        auth.require_csrf(principal, csrf_token)
        ensure_idle(request.app.state)
        # Nothing may change the profile or start a call meanwhile.
        request.app.state.setting_up = True
        try:
            status = await request.app.state.voice.test_profile(principal.account_id, component)
        finally:
            request.app.state.setting_up = False
        return status.model_dump()

    @router.post("/profiles/{component}/activate")
    async def activate_profile(
        component: Component,
        request: Request,
        principal: Annotated[Principal, Depends(get_web_administrator)],
        auth: Annotated[AuthService, Depends(get_auth_service)],
        csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
    ) -> dict:
        auth.require_csrf(principal, csrf_token)
        ensure_idle(request.app.state)
        result = request.app.state.voice.activate_profile(principal.account_id, component)
        request.app.state.tasks.invalidate_preflights(principal.account_id)
        return result.model_dump()

    @router.post("/profiles/decision/deactivate")
    async def deactivate_decision(
        request: Request,
        principal: Annotated[Principal, Depends(get_web_administrator)],
        auth: Annotated[AuthService, Depends(get_auth_service)],
        csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
    ) -> dict:
        """Only the decision model is optional; the others are replaced, not turned off."""
        auth.require_csrf(principal, csrf_token)
        if request.app.state.setting_up:
            raise HTTPException(409, detail={"code": "model_check_running"})
        return request.app.state.voice.deactivate_profile(
            principal.account_id, "decision"
        ).model_dump()

    @router.post("/loopback")
    async def loopback(
        payload: LoopbackRequest,
        request: Request,
        principal: Annotated[Principal, Depends(get_web_administrator)],
        auth: Annotated[AuthService, Depends(get_auth_service)],
        csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
    ) -> dict:
        auth.require_csrf(principal, csrf_token)
        audio = base64.b64decode(payload.audio_base64, validate=True)
        result = await request.app.state.voice_loopback.run(principal.account_id, audio)
        return result.model_dump()

    return router
