from __future__ import annotations

import asyncio
from array import array

import pytest

from aidovox.calls.voice_runtime import VoiceCallRuntime
from aidovox.telephony.audiosocket import (
    FRAME_SAMPLES,
    TYPE_PCM_8K,
    TYPE_TERMINATE,
    TYPE_UUID,
    FrameBuffer,
    encode_frame,
)
from aidovox.telephony.runtime import (
    AudioSocketServer,
    CallRuntime,
    RuntimeRegistry,
    SpeechSegmenter,
    pcm16_to_wav,
)


def samples(values: list[int]) -> array:
    return array("h", values)


def silence(frames: int) -> array:
    return samples([0] * (FRAME_SAMPLES * frames))


def speech(frames: int, level: int = 6000) -> array:
    return samples([level] * (FRAME_SAMPLES * frames))


def to_bytes(values: array) -> bytes:
    return values.tobytes()


def test_segmenter_emits_utterance_after_silence():
    segmenter = SpeechSegmenter()
    assert segmenter.feed(silence(5)) == []
    assert segmenter.feed(speech(20)) == []
    utterances = segmenter.feed(silence(40))
    assert len(utterances) == 1
    # 20 speech frames plus up to the padding window.
    assert 20 * FRAME_SAMPLES <= len(utterances[0]) <= 32 * FRAME_SAMPLES


def test_segmenter_discards_short_blip():
    segmenter = SpeechSegmenter()
    segmenter.feed(silence(3))
    segmenter.feed(speech(1))
    assert segmenter.feed(silence(40)) == []


def test_segmenter_caps_very_long_speech():
    segmenter = SpeechSegmenter(max_speech_ms=500)
    utterances = segmenter.feed(speech(40))
    assert utterances and len(utterances[0]) <= 25 * FRAME_SAMPLES


def test_call_runtime_greeting_and_turn():
    runtime = CallRuntime(
        transcribe=lambda _: "hello there",
        reply=lambda _: "hi, how can I help?",
        synthesize=lambda _: samples([1000] * 24000),
        greeting="welcome",
    )
    opening = runtime.start()
    assert opening and runtime.turns == []

    runtime.push(to_bytes(silence(3) + speech(20) + silence(40)))
    assert [turn["role"] for turn in runtime.turns] == ["user", "agent"]
    assert runtime.turns[0]["text"] == "hello there"
    assert runtime.turns[1]["text"] == "hi, how can I help?"
    assert runtime.poll()


def test_call_runtime_ignores_input_while_speaking():
    runtime = make_runtime(greeting="welcome")
    runtime.start()
    runtime._speak("still talking")  # queue playback directly
    assert runtime._outgoing
    runtime.push(to_bytes(speech(20) + silence(40)))
    # The agent's own audio must not trigger an echo turn.
    assert runtime.turns == []


def test_call_runtime_take_frame_paces_single_frame():
    runtime = make_runtime()
    runtime.start()
    runtime._speak("hello")
    frame = runtime.take_frame()
    assert frame is not None and len(frame) == FRAME_SAMPLES * 2


def test_call_runtime_ignores_empty_transcript():
    runtime = CallRuntime(
        transcribe=lambda _: "   ",
        reply=lambda _: "unused",
        synthesize=lambda _: samples([1] * 8000),
    )
    runtime.start()
    runtime.push(to_bytes(speech(20) + silence(40)))
    assert runtime.turns == []
    assert runtime.poll() == []


def test_call_runtime_finishes_after_max_seconds():
    now = {"value": 0.0}

    def clock() -> float:
        return now["value"]

    runtime = CallRuntime(
        transcribe=lambda _: "x",
        reply=lambda _: "y",
        synthesize=lambda _: samples([1] * 8000),
        max_seconds=10.0,
        clock=clock,
    )
    runtime.start()
    now["value"] = 11.0
    runtime.push(to_bytes(silence(1)))
    assert runtime.finished is True


def test_pcm16_to_wav_has_header():
    payload = pcm16_to_wav(samples([0, 1, 2, 3]), 8000)
    assert payload[:4] == b"RIFF"
    assert payload[8:12] == b"WAVE"


def test_audiosocket_server_roundtrip():
    def factory(_session) -> CallRuntime:
        return CallRuntime(
            transcribe=lambda _: "hello",
            reply=lambda _: "world",
            synthesize=lambda _: samples([1000] * 8000),
            greeting="welcome",
        )

    async def scenario() -> list[tuple[int, bytes]]:
        server = AudioSocketServer("127.0.0.1", 0, factory)
        await server.start()
        port = server.sockets[0].getsockname()[1]
        reader, writer = await asyncio.open_connection("127.0.0.1", port)
        writer.write(encode_frame(TYPE_UUID, bytes(16)))
        writer.write(encode_frame(TYPE_PCM_8K, to_bytes(silence(2))))
        await writer.drain()
        await asyncio.sleep(0.05)
        data = await asyncio.wait_for(reader.read(4096), timeout=2)
        writer.write(encode_frame(TYPE_TERMINATE))
        await writer.drain()
        writer.close()
        await server.stop()
        return FrameBuffer().feed(data)

    frames = asyncio.run(scenario())
    assert frames
    assert all(frame_type == TYPE_PCM_8K for frame_type, _ in frames)
    assert sum(len(payload) for _, payload in frames) > 0


@pytest.mark.parametrize("rate", [8000, 16000])
def test_resample_helper_roundtrip(rate: int):
    from aidovox.telephony.audiosocket import resample_pcm16

    original = samples([0, 1000, -1000, 2000])
    up = resample_pcm16(original, 8000, rate)
    back = resample_pcm16(up, rate, 8000)
    assert len(back) >= len(original)


def make_runtime(**overrides) -> CallRuntime:
    defaults = dict(
        transcribe=lambda _: "hello",
        reply=lambda _: "hi",
        synthesize=lambda _: samples([1000] * 8000),
    )
    defaults.update(overrides)
    return CallRuntime(**defaults)


def test_call_runtime_pause_resume_stop():
    runtime = make_runtime(greeting="welcome")
    assert runtime.start()
    runtime.pause()
    runtime.push(to_bytes(speech(20) + silence(40)))
    assert runtime.turns == [] and runtime.poll() == []
    runtime.resume()
    runtime.push(to_bytes(speech(20) + silence(40)))
    assert runtime.turns
    runtime.stop()
    assert runtime.finished is True and runtime.poll() == []


def test_runtime_registry_control():
    runtime = make_runtime()
    registry = RuntimeRegistry()
    registry.register("call-1", runtime)
    assert registry.active_keys() == ["call-1"]
    assert registry.control("call-1", "pause") is True and runtime.paused is True
    assert registry.control("call-1", "resume") is True and runtime.paused is False
    assert registry.control("call-1", "coach", "offer a refund") is True
    assert runtime.coach_notes == ["offer a refund"]
    assert registry.control("call-1", "stop") is True and runtime.finished is True
    assert registry.control("missing", "pause") is False
    assert registry.control("call-1", "bogus") is False
    registry.drop("call-1")
    assert registry.active_keys() == []


class FakeVoice:
    def __init__(self) -> None:
        self.messages: list[list[dict[str, str]]] = []

    def transcribe(self, _account: str, _audio: bytes) -> str:
        return "hello there"

    def chat(self, _account: str, messages: list[dict[str, str]]) -> str:
        self.messages.append(messages)
        return "sure"

    def synthesize(self, _account: str, _text: str, _fmt: str) -> bytes:
        return samples([1000] * 2400).tobytes()


def test_voice_call_runtime_injects_coach_notes():
    voice = FakeVoice()
    runtime = VoiceCallRuntime(voice, "account").factory(None)
    runtime.coach("mention the order number")
    runtime.push(to_bytes(speech(20) + silence(40)))
    assert voice.messages
    assert any(
        message["content"] == "Operator note: mention the order number"
        for message in voice.messages[-1]
    )


def test_voice_call_runtime_applies_disclosure_guard():
    class Guard:
        def apply(self, text: str) -> str:
            return text.replace("sure", "[скрыто]")

    runtime = VoiceCallRuntime(FakeVoice(), "account", guard=Guard()).factory(None)
    runtime.push(to_bytes(speech(20) + silence(40)))
    assert runtime.turns[-1]["text"] == "[скрыто]"
