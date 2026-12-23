from __future__ import annotations

import httpx
import pytest

from aidovox.storage.database import Database
from aidovox.voice import service as voice_service
from aidovox.voice.contracts import VoiceError, describe_failure
from aidovox.voice.service import VoiceService
from aidovox.voice.turn_log import save_issues, saved_issues


@pytest.fixture
def voice(monkeypatch, tmp_path):
    monkeypatch.setattr(voice_service, "CALL_RETRY_DELAYS", (0, 0))
    database = Database(tmp_path / "test.sqlite3")
    database.open()
    yield VoiceService(database, tmp_path)
    database.close()


def failure(status: int) -> httpx.HTTPStatusError:
    request = httpx.Request("POST", "https://example.invalid/v1")
    return httpx.HTTPStatusError("no", request=request, response=httpx.Response(status))


def scripted(*steps):
    """A request that raises or returns the next step each time."""
    remaining = list(steps)

    def request():
        step = remaining.pop(0)
        if isinstance(step, Exception):
            raise step
        return step

    return request, remaining


@pytest.mark.parametrize("error", [failure(402), failure(429), httpx.ReadTimeout("slow")])
def test_call_repeats_a_request_after_a_passing_failure(voice, error):
    request, remaining = scripted(error, error, "text")
    assert next(voice.for_calls()._attempts("llm_failed", request)) == "text"
    assert not remaining
    save_issues(voice.db, "call", [], 0)
    assert saved_issues(voice.db) == {"call": [{"kind": "retry"}] * 2}


def test_only_calls_repeat_requests(voice):
    request, remaining = scripted(failure(429), "text")
    with pytest.raises(VoiceError):
        next(voice._attempts("llm_failed", request))
    assert remaining == ["text"]


def test_call_does_not_repeat_a_rejected_key(voice):
    request, remaining = scripted(failure(401), "text")
    with pytest.raises(VoiceError) as caught:
        next(voice.for_calls()._attempts("stt_failed", request))
    assert remaining == ["text"]
    assert describe_failure(caught.value) == "stt_failed · HTTP 401"


def test_stream_is_repeated_only_before_its_first_piece(voice):
    def broken(*pieces: str):
        yield from pieces
        raise httpx.ReadError("cut")

    calls = voice.for_calls()
    request, _ = scripted(broken(), iter(["one", "two"]))
    assert list(calls._attempts("llm_failed", request)) == ["one", "two"]

    request, remaining = scripted(broken("one"), iter(["again"]))
    stream = calls._attempts("llm_failed", request)
    assert next(stream) == "one"
    with pytest.raises(VoiceError):
        next(stream)
    assert len(remaining) == 1


def test_no_repeat_after_a_long_wait(voice, monkeypatch):
    monkeypatch.setattr(voice_service, "CALL_RETRY_WINDOW", 0)
    request, remaining = scripted(failure(503), "text")
    with pytest.raises(VoiceError):
        next(voice.for_calls()._attempts("tts_failed", request))
    assert remaining == ["text"]
