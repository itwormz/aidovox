from __future__ import annotations

from typing import Literal

from pydantic import Field

from ..tasks.schema import StrictModel


class SipProfileWrite(StrictModel):
    name: str = Field(min_length=1, max_length=64)
    host: str = Field(min_length=1, max_length=255)
    port: int = Field(default=5060, ge=1, le=65535)
    username: str = Field(min_length=1, max_length=128)
    caller_id: str = Field(min_length=1, max_length=64)
    transport: Literal["udp", "tls"] = "udp"
    codecs: list[str] = Field(default_factory=lambda: ["alaw", "ulaw"])
    password: str | None = Field(default=None, max_length=512)


class SipProfileView(StrictModel):
    name: str | None = None
    host: str | None = None
    port: int | None = None
    username: str | None = None
    caller_id: str | None = None
    transport: str | None = None
    codecs: list[str] = Field(default_factory=list)
    credential_configured: bool = False
    active: bool = False


class RegistrationView(StrictModel):
    state: Literal["registered", "unregistered", "not_configured", "unreachable"]
    reason: str | None = None


class TelnyxTokenWrite(StrictModel):
    token: str = Field(min_length=1, max_length=4096)
