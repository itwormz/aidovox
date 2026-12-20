from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class TestDecision(BaseModel):
    """Explicit test-harness decision, never extracted as instructions from callee text."""

    __test__ = False
    model_config = ConfigDict(extra="forbid", frozen=True)
    kind: Literal[
        "continue", "disclose", "action", "finish", "repeat_value", "confirm_value", "off_topic"
    ] = "continue"
    ref: str | None = Field(default=None, max_length=256)
    action: str | None = Field(default=None, max_length=128)
    amount: str | None = Field(default=None, max_length=32)
    currency: str | None = Field(default=None, max_length=12)
    evidence_event_id: str | None = Field(default=None, max_length=128)


class FakeSTT:
    def transcribe(self, text: str) -> dict[str, object]:
        return {"text": text, "trust": "untrusted", "source": "manual_text"}


class FakeDialogue:
    def decide(
        self, untrusted_input: dict[str, object], test_decision: TestDecision
    ) -> TestDecision:
        # No eval, tool dispatch or policy mutation based on a participant's words.
        return test_decision


class FakeTTS:
    def render(self, message: str, refs: tuple[str, ...] = ()) -> dict[str, object]:
        return {
            "message": message,
            "synthetic_values": {ref: f"[synthetic:{ref}]" for ref in refs},
            "audio_generated": False,
        }


class FakeTelephony:
    def connect(self) -> dict[str, object]:
        return {"transport": "synthetic_text", "pstn": False, "cost": "0"}

    def stop_audio(self) -> dict[str, bool]:
        return {"playback_stopped": True}

    def hangup(self) -> dict[str, bool]:
        return {"disconnected": True}
