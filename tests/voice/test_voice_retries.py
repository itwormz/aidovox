from __future__ import annotations

from collections.abc import AsyncGenerator

import httpx
import pytest
from support.scripted_call import Plain

from aidovox.storage.database import Database
from aidovox.voice import service as voice_service
from aidovox.voice.contracts import VoiceError, describe_failure
from aidovox.voice.service import VoiceService


@pytest.fixture
def voice(monkeypatch, tmp_path):
    monkeypatch.setattr(voice_service, "CALL_RETRY_DELAYS", (0, 0))
    database = Database(tmp_path / "test.sqlite3")
    database.open()
    yield Plain(VoiceService(database, tmp_path))
    database.close()


def failure(status: int) -> httpx.HTTPStatusError:
    request = httpx.Request("POST", "https://example.invalid/v1")
    return httpx.HTTPStatusError("no", request=request, response=httpx.Response(status))


def scripted(*steps):
    """A request that raises or returns the next step each time."""
    remaining = list(steps)

    def request():
        step = remaining.pop(0)
        return step if isinstance(step, AsyncGenerator) else answer(step)

    async def answer(step):
        if isinstance(step, Exception):
            raise step
        return step

    return request, remaining


async def stream(*pieces: str, cut: bool = False):
    for piece in pieces:
        yield piece
    if cut:
        raise httpx.ReadError("cut")


@pytest.mark.parametrize("error", [failure(402), failure(429), httpx.ReadTimeout("slow")])
def test_call_repeats_a_request_after_a_passing_failure(voice, error):
    request, remaining = scripted(error, error, "text")
    repeated = []
    calls = voice.for_calls(lambda: repeated.append(1))
    assert next(calls._attempts("llm_failed", request)) == "text"
    assert not remaining
    assert len(repeated) == 2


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
    calls = voice.for_calls()
    request, _ = scripted(stream(cut=True), stream("one", "two"))
    assert list(calls._attempts("llm_failed", request)) == ["one", "two"]

    request, remaining = scripted(stream("one", cut=True), stream("again"))
    pieces = calls._attempts("llm_failed", request)
    assert next(pieces) == "one"
    with pytest.raises(VoiceError):
        next(pieces)
    assert len(remaining) == 1


def test_no_repeat_after_a_long_wait(voice, monkeypatch):
    monkeypatch.setattr(voice_service, "CALL_RETRY_WINDOW", 0)
    request, remaining = scripted(failure(503), "text")
    with pytest.raises(VoiceError):
        next(voice.for_calls()._attempts("tts_failed", request))
    assert remaining == ["text"]
