from __future__ import annotations

from typing import Literal

from pydantic import Field

from ..tasks.schema import StrictModel

# "decision" is optional: it answers yes/no questions about a finished call.
Component = Literal["stt", "llm", "tts", "decision"]
# "local_worker" is only for the synthetic models of tests and demos.
SourceKind = Literal["local_worker", "local_endpoint", "external_endpoint"]
ProfileState = Literal["missing", "saved_untested", "testing", "tested", "failed", "active"]
HealthCode = Literal[
    "ok",
    "not_configured",
    "unsupported_source",
    "browser",
    "dns",
    "connect",
    "tls",
    "auth",
    "protocol",
    "model",
    "capability",
    "timeout",
]
MetricName = Literal[
    "stt_final",
    "llm_first_token",
    "llm_total",
    "tts_first_audio",
    "tts_total",
    "decision_total",
    "turn",
]
StatusContext = Literal["synthetic_test", "current_call", "recent_5m", "recent_1h"]


class VoiceError(ValueError):
    def __init__(self, code: str, status: int = 422):
        super().__init__(code)
        self.code, self.status = code, status


def describe_failure(error: BaseException) -> str:
    """A short safe reason for logs and the operator: no address, token or message."""
    response = getattr(error, "response", None) or getattr(error.__cause__, "response", None)
    reason = getattr(error, "code", "") or type(error).__name__
    status = getattr(response, "status_code", None)
    return f"{reason} · HTTP {status}" if status else str(reason)


class LatencyMetric(StrictModel):
    name: MetricName
    current_ms: float | None = None
    p95_ms: float | None = None
    target_ms: float | None = None


class Capability(StrictModel):
    model: str
    device: str
    streaming: bool
    formats: list[str]
    languages: list[str]


class Health(StrictModel):
    ok: bool
    code: HealthCode
    latency_ms: float | None = None


class ProbeResult(StrictModel):
    capability: Capability | None = None
    health: Health
    latency: list[LatencyMetric] = Field(default_factory=list)


class ComponentProfileWrite(StrictModel):
    """Write-only profile input. ``token`` is never echoed back or stored in SQLite."""

    source_kind: SourceKind
    adapter: str = Field(min_length=1, max_length=64)
    model_id: str = Field(min_length=1, max_length=128)
    base_url: str | None = Field(default=None, max_length=512)
    # The address is on the operator's computer; an open AidoVox tab carries the requests.
    via_browser: bool = False
    timeout_seconds: int = Field(default=30, ge=1, le=600)
    headers: dict[str, str] = Field(default_factory=dict)
    voice: str | None = Field(default=None, max_length=64)
    token: str | None = Field(default=None, max_length=4096)


class ComponentProfileView(StrictModel):
    component: Component
    source_kind: SourceKind | None = None
    adapter: str | None = None
    model_id: str | None = None
    base_url: str | None = None
    via_browser: bool = False
    timeout_seconds: int | None = None
    headers: dict[str, str] = Field(default_factory=dict)
    voice: str | None = None
    credential_configured: bool = False
    credential_hint: str | None = None
    state: ProfileState = "missing"
    active: bool = False
    placeholder: bool = False
    tested_at: str | None = None


class ComponentStatus(StrictModel):
    component: Component
    state: ProfileState
    source_kind: SourceKind | None = None
    active: bool = False
    credential_configured: bool = False
    placeholder: bool = False
    capability: Capability | None = None
    health: Health
    latency: list[LatencyMetric] = Field(default_factory=list)


class StatusReport(StrictModel):
    context: StatusContext
    components: list[ComponentStatus]
    end_to_end: LatencyMetric | None = None
    generated_at: float


ReferenceStatus = Literal["draft", "verified", "failed"]


class VoiceProfileCreate(StrictModel):
    display_name: str = Field(min_length=1, max_length=128)
    consent_confirmed: bool


class VoiceReferenceWrite(StrictModel):
    locale: str = Field(min_length=2, max_length=16)
    format: Literal["wav"] = "wav"
    audio_base64: str = Field(min_length=1)
    transcript: str | None = Field(default=None, max_length=2000)


class VoiceReferenceView(StrictModel):
    id: str
    locale: str
    transcript: str | None = None
    recognized: str | None = None
    match_ratio: float | None = None
    duration_ms: int
    quality: dict[str, object]
    status: ReferenceStatus
    created_at: str


class VoiceProfileView(StrictModel):
    id: str
    display_name: str
    consent_confirmed: bool
    active: bool
    references: list[VoiceReferenceView] = Field(default_factory=list)
    created_at: str
    updated_at: str


class LoopbackRequest(StrictModel):
    audio_base64: str = Field(min_length=1)
    format: Literal["wav"] = "wav"


class LoopbackView(StrictModel):
    transcript: str
    reply: str
    audio_base64: str
    audio_format: Literal["mp3"] = "mp3"
    segments: int
    interrupted: bool
    stt_ms: float
    llm_ms: float
    tts_ms: float
    total_ms: float
