from __future__ import annotations

import json
import socket
import ssl

import httpx
import pytest
from support.scripted_call import Plain

from aidovox.voice.adapters import (
    FakeVoiceAdapter,
    OpenAICompatibleAdapter,
    build_adapter,
)
from aidovox.voice.contracts import ComponentProfileView, VoiceError
from aidovox.voice.service import is_transient


def profile(component="llm", **values) -> ComponentProfileView:
    payload = {
        "component": component,
        "adapter": "openai_compatible",
        "model_id": "synthetic-model",
        "base_url": "https://example.invalid/v1",
        "timeout_seconds": 5,
    }
    payload.update(values)
    return ComponentProfileView(**payload)


def adapter(component="llm", token="synthetic-token", handler=None, **values):
    transport = httpx.MockTransport(handler) if handler else None
    model = OpenAICompatibleAdapter(component, profile(component, **values), token, transport)
    return Plain(model)


def model_handler(request: httpx.Request) -> httpx.Response:
    if request.url.path.endswith("/models"):
        return httpx.Response(200, json={"data": [{"id": "synthetic-model"}]})
    if request.url.path.endswith("/audio/transcriptions"):
        return httpx.Response(200, json={"text": ""})
    if request.url.path.endswith("/audio/speech"):
        return httpx.Response(200, content=b"\x00\x00" * 64)
    if request.url.path.endswith("/chat/completions"):
        body = 'data: {"choices":[{"delta":{"content":"ok"}}]}\n\ndata: [DONE]\n\n'
        return httpx.Response(200, text=body)
    return httpx.Response(404)


def test_health_maps_http_and_transport_failures_to_safe_codes():
    assert adapter(handler=lambda r: httpx.Response(401)).probe().health.code == "auth"
    assert adapter(handler=lambda r: httpx.Response(403)).probe().health.code == "auth"
    assert adapter(handler=lambda r: httpx.Response(500)).probe().health.code == "protocol"
    missing = adapter(
        model_id="wanted",
        handler=lambda r: httpx.Response(200, json={"data": [{"id": "other"}]}),
    )
    assert missing.probe().health.code == "model"

    def connect(request):
        raise httpx.ConnectError("boom", request=request)

    assert adapter(handler=connect).probe().health.code == "connect"

    def dns(request):
        error = httpx.ConnectError("dns", request=request)
        error.__cause__ = socket.gaierror("name resolution")
        raise error

    assert adapter(handler=dns).probe().health.code == "dns"

    def dns_behind_the_http_library(request):
        try:
            raise socket.gaierror("name resolution")
        except socket.gaierror:
            raise httpx.ConnectError("dns", request=request)  # noqa: B904 - as httpcore does

    assert adapter(handler=dns_behind_the_http_library).probe().health.code == "dns"

    def tls(request):
        error = httpx.ConnectError("tls", request=request)
        error.__cause__ = ssl.SSLError("bad certificate")
        raise error

    assert adapter(handler=tls).probe().health.code == "tls"

    def slow(request):
        raise httpx.ReadTimeout("slow", request=request)

    assert adapter(handler=slow).probe().health.code == "timeout"


def test_probe_requires_endpoint_and_write_only_token():
    assert adapter(handler=model_handler, base_url=None).probe().health.code == "not_configured"
    assert adapter(token=None, handler=model_handler).probe().health.code == "auth"


def test_openrouter_whisper_requests_language_metadata_only_for_call_transcription():
    formats = []

    def handle(request):
        formats.append(json.loads(request.content).get("response_format"))
        return httpx.Response(200, json={"text": "Добрий день", "language": "uk"})

    whisper = adapter(
        "stt",
        handler=handle,
        model_id="openai/whisper-large-v3",
        base_url="https://openrouter.ai/api/v1",
    )
    assert whisper.transcribe(b"audio") == "Добрий день"
    assert whisper.transcribe_with_language(b"audio") == ("Добрий день", "uk")
    assert formats == [None, "verbose_json"]


@pytest.mark.parametrize(
    ("component", "metric"),
    [
        ("stt", "stt_final"),
        ("llm", "llm_first_token"),
        ("tts", "tts_first_audio"),
    ],
)
def test_probe_warmup_returns_measured_latency(component, metric):
    result = adapter(
        component, handler=model_handler, voice="alloy" if component == "tts" else None
    ).probe()
    assert result.health.ok and result.health.code == "ok"
    assert result.capability is not None and result.capability.device == "remote"
    assert metric in {item.name for item in result.latency}
    assert all(item.current_ms is not None for item in result.latency)


def test_build_adapter_selects_fake_real_or_unsupported():
    assert isinstance(build_adapter("llm", profile(adapter="fake_llm")), FakeVoiceAdapter)
    assert isinstance(
        build_adapter("llm", profile(adapter="openai_compatible")), OpenAICompatibleAdapter
    )
    assert build_adapter("llm", profile(adapter="unknown")) is None
    assert build_adapter("stt", profile("stt", adapter="openai_compatible")) is not None
    assert build_adapter("tts", profile("tts", adapter="openai_compatible")) is not None


def test_transcription_sends_the_call_language_and_chat_turns_reasoning_off():
    bodies = []

    def handler(request):
        bodies.append(json.loads(request.content))
        if request.url.path.endswith("/chat/completions"):
            return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})
        return httpx.Response(200, json={"text": "ok"})

    def build(component, url):
        return adapter(component, handler=handler, base_url=url)

    router = "https://openrouter.ai/api/v1"
    build("stt", router).transcribe(b"audio", language="es")
    build("stt", router).transcribe(b"audio")
    build("llm", router).chat([{"role": "user", "content": "hi"}])
    build("llm", "http://localhost:1234/v1").chat([{"role": "user", "content": "hi"}])
    assert bodies[0]["language"] == "es" and "language" not in bodies[1]
    assert bodies[2]["reasoning"] == {"effort": "none"}
    assert "reasoning" not in bodies[3]


def test_chat_stream_yields_text_and_reports_a_late_failure():
    lines = [
        ": keep-alive",
        'data: {"choices":[{"delta":{"role":"assistant","content":""}}]}',
        'data: {"choices":[{"delta":{"content":"one "}}]}',
        'data: {"choices":[{"delta":{"content":"two"}}]}',
    ]

    def stream(last: str):
        body = "\n\n".join([*lines, last, ""])
        return adapter(handler=lambda _request: httpx.Response(200, text=body)).chat_stream([])

    assert list(stream("data: [DONE]")) == ["one ", "two"]
    done = 'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}'
    assert list(stream(done)) == ["one ", "two"]
    with pytest.raises(httpx.HTTPStatusError) as caught:
        list(stream('data: {"error":{"code":502},"choices":[]}'))
    assert is_transient(caught.value)
    with pytest.raises(VoiceError):
        list(stream('data: {"error":{"code":"broken"},"choices":[]}'))
    with pytest.raises(httpx.RemoteProtocolError) as cut:
        list(stream(": keep-alive"))
    assert is_transient(cut.value)


def test_chat_stream_gives_up_on_keep_alive_comments_without_data(monkeypatch):
    ticks = iter(range(0, 1000, 5))
    monkeypatch.setattr("aidovox.voice.adapters.time.monotonic", lambda: next(ticks))
    body = ": processing\n\n" * 50 + "data: [DONE]\n\n"
    stream = adapter(handler=lambda _request: httpx.Response(200, text=body)).chat_stream([])
    with pytest.raises(httpx.ReadTimeout):
        list(stream)


@pytest.mark.parametrize(
    ("base_url", "expected"),
    [("https://openrouter.ai/api/v1", 900), ("https://example.invalid/v1", None)],
)
def test_reply_limit_is_sent_only_to_openrouter(base_url: str, expected: int | None):
    sent = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})

    model = adapter(handler=handler, base_url=base_url)
    model.max_tokens = 900
    assert model.chat([]) == "ok"
    assert sent[0].get("max_tokens") == expected
