from __future__ import annotations

from typing import Literal

from .tasks.schema import StrictModel
from .telephony.service import TelephonyService
from .voice.contracts import Component
from .voice.profiles import VoiceProfileService
from .voice.service import VoiceService

ReadinessName = Literal[
    "core",
    "stt",
    "tts",
    "llm",
    "dialogue",
    "voice",
    "telephony",
    "exception_templates",
    "privacy_defaults",
]


class ReadinessComponent(StrictModel):
    component: ReadinessName
    state: str


class ReadinessReport(StrictModel):
    components: list[ReadinessComponent]
    can_create_tasks: bool
    can_run_dry_run: bool
    can_call: bool
    warnings: list[str] = []


class ReadinessService:
    """Server-provided readiness so the UI never computes call permission itself."""

    def __init__(
        self,
        voice: VoiceService,
        voice_profiles: VoiceProfileService,
        telephony: TelephonyService | None = None,
    ):
        self.voice = voice
        self.voice_profiles = voice_profiles
        self.telephony = telephony

    async def report(self, account_id: str) -> ReadinessReport:
        stt = self._component(account_id, "stt")
        llm = self._component(account_id, "llm")
        tts = self._component(account_id, "tts")
        dialogue = {
            "active": "ready",
            "placeholder": "placeholder",
            "browser_offline": "browser_offline",
        }.get(llm, "missing")
        synthesis = self.voice.get_profile(account_id, "tts")
        named_voice = (
            tts == "active"
            and synthesis.adapter == "openai_compatible"
            and bool((synthesis.voice or "").strip())
        )
        voice = "ready" if named_voice or self.voice_profiles.has_active(account_id) else "missing"
        telephony = await self._telephony(account_id)
        components = [
            ReadinessComponent(component="core", state="ready"),
            ReadinessComponent(component="stt", state=stt),
            ReadinessComponent(component="tts", state=tts),
            ReadinessComponent(component="llm", state=llm),
            ReadinessComponent(component="dialogue", state=dialogue),
            ReadinessComponent(component="voice", state=voice),
            ReadinessComponent(component="telephony", state=telephony),
            ReadinessComponent(component="exception_templates", state="missing"),
            ReadinessComponent(component="privacy_defaults", state="needs_choice"),
        ]
        return ReadinessReport(
            components=components,
            can_create_tasks=True,
            can_run_dry_run=True,
            can_call=all(
                state in ("ready", "active") for state in (stt, llm, tts, voice, telephony)
            ),
            warnings=self._warnings(account_id),
        )

    def _component(self, account_id: str, component: Component) -> str:
        state = self.voice.component_state(account_id, component)
        if state == "active" and self.voice.is_placeholder(account_id, component):
            return "placeholder"
        if state == "active" and self.voice.browser_offline(account_id, component):
            return "browser_offline"
        return state

    async def _telephony(self, account_id: str) -> str:
        if self.telephony is None:
            return "missing"
        profile = self.telephony.get_profile(account_id)
        if profile.host:
            registration = await self.telephony.registration_status(account_id)
            if registration.state == "registered":
                return "ready"
            if registration.state == "not_configured":
                return "configured"
            return {
                "unregistered": "unregistered",
                "unreachable": "unreachable",
            }.get(registration.state, "unknown")
        if self.telephony.telnyx_configured():
            return "configured"
        return "missing"

    def _warnings(self, account_id: str) -> list[str]:
        boundaries: dict[Component, str] = {
            "llm": "remote_llm_data_boundary",
            "decision": "remote_decision_data_boundary",
        }
        return [
            warning
            for component, warning in boundaries.items()
            if self.voice.component_state(account_id, component) == "active"
            and self.voice.source_kind(account_id, component) == "external_endpoint"
        ]
