from __future__ import annotations

import asyncio
import json
import threading
import time
from array import array
from types import SimpleNamespace

import pytest

from aidovox.calls.dialogue import DisclosureGuard
from aidovox.calls.voice_runtime import VoiceCallRuntime, ready_speech
from aidovox.telephony.audiosocket import (
    FRAME_SAMPLES,
    TYPE_PCM_8K,
    TYPE_TERMINATE,
    TYPE_UUID,
    FrameBuffer,
    encode_frame,
)
from aidovox.telephony.runtime import (
    MAX_FAILURES,
    AudioSocketServer,
    CallRuntime,
    KeypadError,
    KeypadJob,
    RuntimeRegistry,
    SpeechSegmenter,
    SpokenReply,
    pcm16_to_wav,
    quiet_share,
)
from aidovox.voice.contracts import VoiceError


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

    def transcribe(self, _account: str, _audio: bytes, _language: str = "") -> str:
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


def test_call_runtime_presses_keys_without_speaking():
    sent: list[str] = []
    runtime = make_runtime(reply=lambda _: SpokenReply("", dtmf="2"))
    runtime.send_dtmf = sent.append
    runtime.push(to_bytes(speech(20) + silence(40)))
    assert sent == ["2"]
    assert runtime.turns[-1] == {"role": "agent", "text": "", "dtmf": "2", "turn": 1}
    assert runtime.poll() == []


def test_call_runtime_speaks_after_pressing_keys():
    sent: list[str] = []
    runtime = make_runtime(reply=lambda _: SpokenReply("One moment.", dtmf="12#"))
    runtime.send_dtmf = sent.append
    runtime.push(to_bytes(speech(20) + silence(40)))
    assert sent == ["12#"] and runtime.poll()


def test_call_runtime_listens_when_the_reply_is_empty():
    runtime = make_runtime(reply=lambda _: SpokenReply(""))
    runtime.push(to_bytes(speech(20) + silence(40)))
    assert runtime.turns == [{"role": "user", "text": "hello", "turn": 1}]
    assert runtime.poll() == []


def test_call_runtime_rejects_keys_without_a_pbx_or_with_bad_input():
    runtime = make_runtime()
    assert runtime.press("1") is False
    sent: list[str] = []
    runtime.send_dtmf = sent.append
    assert runtime.press("1a") is False and runtime.press("") is False
    assert runtime.press("*9#") is True and sent == ["*9#"]
    runtime.stop()
    assert runtime.press("1") is False


def test_runtime_registry_presses_keys_for_the_operator():
    sent: list[str] = []
    runtime = make_runtime()
    registry = RuntimeRegistry()
    registry.register("call-1", runtime)
    assert registry.control("call-1", "dtmf", "3") is False
    runtime.send_dtmf = sent.append
    assert registry.control("call-1", "dtmf", "3") is True
    assert sent == ["3"]
    assert runtime.coach_notes == ["The operator pressed 3 on the keypad."]
    assert runtime.status()["keypad"] is True


def test_audiosocket_server_sends_keys_for_its_call():
    sent: list[tuple[str, str]] = []
    call_id = bytes(range(16))

    async def dtmf_sender(channel: str, keys: str) -> None:
        sent.append((channel, keys))

    def factory(_session) -> CallRuntime:
        return make_runtime(reply=lambda _: SpokenReply("", dtmf="1#"))

    async def scenario() -> None:
        server = AudioSocketServer(
            "127.0.0.1", 0, factory, registry=RuntimeRegistry(), dtmf_sender=dtmf_sender
        )
        await server.start()
        port = server.sockets[0].getsockname()[1]
        reader, writer = await asyncio.open_connection("127.0.0.1", port)
        writer.write(encode_frame(TYPE_UUID, call_id))
        writer.write(encode_frame(TYPE_PCM_8K, to_bytes(speech(20) + silence(40))))
        await writer.drain()
        for _ in range(100):
            if len(sent) == 2:
                break
            await asyncio.sleep(0.02)
        writer.write(encode_frame(TYPE_TERMINATE))
        await writer.drain()
        writer.close()
        await server.stop()

    asyncio.run(scenario())
    # Digits go one by one, so a failure always knows how many were played.
    assert sent == [(call_id.hex(), "1"), (call_id.hex(), "#")]


class KeypadVoice(FakeVoice):
    def __init__(self, replies: list[str]) -> None:
        super().__init__()
        self.replies = iter(replies)

    def chat(self, _account: str, messages: list[dict[str, str]]) -> str:
        self.messages.append(messages)
        return next(self.replies)


def test_voice_call_runtime_presses_keys_within_the_limit():
    replies = [json.dumps({"text": "", "dtmf": str(n)}) for n in range(1, 5)]
    voice = KeypadVoice(replies)
    runtime = VoiceCallRuntime(voice, "account").factory(None)
    sent: list[str] = []
    runtime.send_dtmf = sent.append
    for _ in replies:
        runtime.push(to_bytes(speech(20) + silence(40)))
    # Calls without a scenario allow three menu choices.
    assert sent == ["1", "2", "3"]
    assert '"dtmf"' in voice.messages[0][0]["content"]
    assert {
        "role": "assistant",
        "content": '{"dtmf": "1", "text": "", "end_call": false}',
    } in voice.messages[-1]


def test_voice_call_runtime_ignores_malformed_or_protected_keys():
    class Guard:
        def apply(self, text: str) -> str:
            return text.replace("12345678", "[скрыто]")

    voice = KeypadVoice(['{"text": "", "dtmf": "1 2"}', '{"text": "", "dtmf": "12345678#"}'])
    runtime = VoiceCallRuntime(voice, "account", guard=Guard()).factory(None)
    sent: list[str] = []
    runtime.send_dtmf = sent.append
    runtime.push(to_bytes(speech(20) + silence(40)))
    runtime.push(to_bytes(speech(20) + silence(40)))
    assert sent == []


def wait_for(condition, timeout: float = 2.0) -> None:
    import time

    deadline = time.monotonic() + timeout
    while not condition():
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.01)


def test_call_runtime_translates_lines_for_the_operator():
    calls: list[tuple[str, str]] = []

    def translate(text: str, language: str) -> str:
        calls.append((text, language))
        return f"{language}:{text}"

    runtime = make_runtime(greeting="welcome", translate=translate)
    runtime.start()
    runtime.push(to_bytes(speech(20) + silence(40)))
    assert runtime.status()["translation_available"] is True
    assert runtime.set_translation("ru") is True
    wait_for(lambda: len(runtime.translations) == 3)
    assert runtime.translations[-1] == {"language": "ru", "text": "ru:welcome"}
    assert [turn["translation"]["text"] for turn in runtime.transcript()] == ["ru:hello", "ru:hi"]
    # Lines after enabling are translated as they arrive.
    runtime.poll()
    runtime.push(to_bytes(speech(20) + silence(40)))
    wait_for(lambda: len(runtime.translations) == 5)
    # A new language replaces old translations; turning it off keeps the call going.
    runtime.set_translation("es")
    wait_for(lambda: all(t["language"] == "es" for t in runtime.translations.values()))
    assert runtime.set_translation("") is True and runtime.status()["translation"] == ""
    assert "translation" not in runtime.turns[0]
    runtime.stop()


def test_call_runtime_translation_failures_never_break_the_call():
    def translate(text: str, _language: str) -> str:
        raise RuntimeError("provider down")

    runtime = make_runtime(translate=translate)
    assert make_runtime().set_translation("ru") is False
    runtime.set_translation("ru")
    runtime.push(to_bytes(speech(20) + silence(40)))
    assert [turn["role"] for turn in runtime.turns] == ["user", "agent"]
    runtime.stop()
    assert runtime.translations == {}


def test_voice_call_runtime_translates_only_other_languages():
    voice = KeypadVoice(["Здравствуйте, чем могу помочь?"])
    runtime = VoiceCallRuntime(voice, "account").factory(None)
    assert runtime.translate("Good morning, how can I help you today?", "en") == (
        "Good morning, how can I help you today?"
    )
    assert voice.messages == []
    assert runtime.translate("Buenos días, ¿en qué puedo ayudarle hoy?", "ru") == (
        "Здравствуйте, чем могу помочь?"
    )
    instruction, line = voice.messages[0]
    assert "into Russian" in instruction["content"]
    assert line == {"role": "user", "content": "Buenos días, ¿en qué puedo ayudarle hoy?"}


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def test_call_runtime_opens_after_silence_when_nobody_speaks():
    clock = Clock()
    runtime = make_runtime(greeting="welcome", greet_on_answer=False, clock=clock)
    assert runtime.start() == [] and runtime.greeting_pending
    runtime.push(to_bytes(silence(10)))
    assert runtime.poll() == []
    clock.now = 2.5
    runtime.push(to_bytes(silence(1)))
    assert runtime.turns == [{"role": "agent", "text": "welcome", "turn": 0}]
    assert runtime.poll() and not runtime.greeting_pending


def test_call_runtime_keeps_listening_to_a_menu_instead_of_greeting():
    clock = Clock()
    runtime = make_runtime(
        greeting="welcome",
        greet_on_answer=False,
        clock=clock,
        reply=lambda _: SpokenReply("", line="ivr"),
    )
    runtime.start()
    runtime.push(to_bytes(speech(150) + silence(40)))
    clock.now = 10
    runtime.push(to_bytes(silence(40)))
    assert runtime.greeting_pending and runtime.poll() == []
    assert runtime.turns == [{"role": "user", "text": "hello", "turn": 1, "line": "ivr"}]


def test_call_runtime_tracks_hold_and_ends_at_the_scenario_limit():
    clock = Clock()
    lines = iter(["hold", "hold", "person"])
    runtime = make_runtime(
        clock=clock,
        reply=lambda _: SpokenReply("", line=next(lines), note="waiting for billing"),
        hold_alert_seconds=60,
        max_hold_seconds=120,
    )
    runtime.start()
    runtime.push(to_bytes(speech(20) + silence(40)))
    assert runtime.status()["line"] == "hold" and runtime.turns[-1]["note"] == "waiting for billing"
    clock.now = 70
    runtime.push(to_bytes(speech(20) + silence(40)))
    assert runtime.status()["hold_seconds"] == 70 and runtime.status()["hold_alert"] is True
    runtime.push(to_bytes(speech(20) + silence(40)))
    assert runtime.status()["hold_seconds"] == 0 and runtime.status()["hold_alert"] is False

    held = make_runtime(
        clock=clock, reply=lambda _: SpokenReply("", line="hold"), max_hold_seconds=120
    )
    held.start()
    held.push(to_bytes(speech(20) + silence(40)))
    clock.now = 200
    held.push(to_bytes(silence(1)))
    assert held.finished and held.status()["end_reason"] == "hold_limit"


class MenuVoice(KeypadVoice):
    def __init__(self, transcripts: list[str], replies: list[str]) -> None:
        super().__init__(replies)
        self.transcripts = iter(transcripts)

    def transcribe(self, _account: str, _audio: bytes, _language: str = "") -> str:
        return next(self.transcripts)


def test_voice_call_runtime_opens_at_once_for_a_short_hello():
    voice = MenuVoice(["Hello?"], [])
    runtime = VoiceCallRuntime(voice, "account", greeting="Good morning.").factory(None)
    runtime.start()
    runtime.push(to_bytes(speech(20) + silence(40)))
    assert voice.messages == []
    assert runtime.turns[-1]["text"] == "Good morning." and not runtime.greeting_pending
    assert runtime.turns[0]["line"] == "person"


def test_voice_call_runtime_asks_the_model_about_a_short_recording():
    voice = MenuVoice(
        ["Please hold."], [json.dumps({"text": "", "line": "hold", "note": "On hold."})]
    )
    runtime = VoiceCallRuntime(voice, "account", greeting="Good morning.").factory(None)
    runtime.start()
    runtime.push(to_bytes(speech(20) + silence(40)))
    assert len(voice.messages) == 1 and runtime.greeting_pending
    assert runtime.turns[0]["line"] == "hold"


def test_voice_call_runtime_walks_a_menu_then_greets_the_person():
    voice = MenuVoice(
        ["Welcome. For billing press 1, for support press 2.", "Hello, support, Anna speaking."],
        [
            json.dumps({"text": "", "dtmf": "2", "line": "ivr", "note": "Support fits the goal."}),
            json.dumps({"text": "Hi Anna!", "line": "person"}),
        ],
    )
    runtime = VoiceCallRuntime(voice, "account", greeting="Good morning.").factory(None)
    sent: list[str] = []
    runtime.send_dtmf = sent.append
    runtime.start()
    runtime.push(to_bytes(speech(150) + silence(40)))
    assert sent == ["2"] and runtime.greeting_pending
    assert runtime.turns[-1]["note"] == "Support fits the goal."
    assert "opening line has not been spoken" in voice.messages[0][-1]["content"]
    assert '"line"' in voice.messages[0][0]["content"]
    runtime.push(to_bytes(speech(150) + silence(40)))
    # The configured opening is spoken verbatim, not the model's improvised text.
    assert runtime.turns[-1]["text"] == "Good morning." and not runtime.greeting_pending
    assert [turn.get("line") for turn in runtime.turns if turn["role"] == "user"] == [
        "ivr",
        "person",
    ]


def test_call_runtime_feeds_listeners_without_blocking_the_call():
    runtime = make_runtime()

    async def scenario() -> list[bytes | None]:
        listener = runtime.listen()
        runtime.broadcast(0, b"\x01\x00" * FRAME_SAMPLES)
        runtime.broadcast(1, b"\x02\x00" * FRAME_SAMPLES)
        first = [listener.get_nowait(), listener.get_nowait()]
        for _ in range(600):  # an absent reader only loses frames
            runtime.broadcast(0, bytes(FRAME_SAMPLES * 2))
        assert runtime.status()["listeners"] == 1 and listener.full()
        runtime.end_listeners()
        rest = []
        while not listener.empty():
            rest.append(listener.get_nowait())
        return first, rest

    (callee, agent), rest = asyncio.run(scenario())
    assert callee[0] == 0 and agent[0] == 1 and len(callee) == FRAME_SAMPLES * 2 + 1
    assert rest[-1] is None and runtime.listeners == set()


def test_operator_takeover_speaks_records_and_hands_back():
    remembered: list[tuple[str, str]] = []
    texts = iter(["Can I help you?", "Yes, I am calling about the refund."])
    runtime = make_runtime(
        transcribe=lambda _: next(texts),
        reply=lambda _: pytest.fail("the assistant must not answer during a takeover"),
        remember=lambda role, text: remembered.append((role, text)),
    )
    runtime.start()
    runtime.set_takeover(True)
    assert runtime.status()["takeover"] is True
    # The other side is transcribed but not answered.
    runtime.push(to_bytes(speech(20) + silence(40)))
    # The operator's microphone goes to the line and is transcribed in the background.
    runtime.speak_operator(to_bytes(speech(20) + silence(30)) + b"\x00")
    assert len(runtime.poll()) == 50
    wait_for(lambda: len(runtime.turns) == 2)
    assert [(t["role"], t["text"]) for t in runtime.turns] == [
        ("user", "Can I help you?"),
        ("operator", "Yes, I am calling about the refund."),
    ]
    assert remembered == [(t["role"], t["text"]) for t in runtime.turns]
    runtime.set_takeover(False)
    runtime.speak_operator(to_bytes(speech(5)))
    assert runtime.poll() == []
    assert runtime.coach_notes == [
        "The operator spoke with the other side directly; continue from there."
    ]


def test_a_reply_starts_playing_before_it_is_fully_synthesized():
    playing: list[bool] = []

    def stream(_text):
        for _ in range(4):
            yield array("h", [1000] * (3 * FRAME_SAMPLES * 20))  # 400 ms at 24 kHz
            playing.append(bool(runtime._outgoing))

    runtime = make_runtime(
        reply=lambda _: SpokenReply("A long answer.", True), synthesize_stream=stream
    )
    runtime.start()
    runtime.push(to_bytes(speech(20) + silence(40)))
    assert playing[0] is True
    reports: list[dict] = []
    frames = 0
    while runtime.take_frame(session_id="s", report=reports.append) is not None:
        frames += 1
    assert frames == 80 and reports[0]["reply_audio_ms"] == 1600
    assert runtime.finished  # the hang-up waits for the last frame


def test_a_takeover_during_synthesis_drops_the_rest_of_the_reply():
    def stream(_text):
        yield array("h", [1000] * (3 * FRAME_SAMPLES * 20))
        runtime.set_takeover(True, owner=object())
        yield array("h", [1000] * (3 * FRAME_SAMPLES * 20))

    runtime = make_runtime(reply=lambda _: SpokenReply("Bye.", True), synthesize_stream=stream)
    runtime.start()
    runtime.push(to_bytes(speech(20) + silence(40)))
    assert runtime.poll() == [] and runtime.end_reason == ""


def test_a_call_ended_without_a_result_gets_one_afterwards():
    asked: list[int] = []

    def report():
        asked.append(1)
        return "resolved", {"price": "30"}

    runtime = make_runtime(reply=lambda _: SpokenReply("Goodbye.", True), report=report)
    runtime.start()
    runtime.complete_report()
    assert not asked  # nobody talked: no paid request
    runtime.push(to_bytes(speech(20) + silence(40)))
    runtime.complete_report()
    runtime.complete_report()
    assert asked == [1]
    assert runtime.summary()["outcome"] == "resolved"
    assert runtime.summary()["result"] == {"price": "30"}


def test_talking_to_someone_ends_the_hold_even_without_a_line_mark():
    runtime = make_runtime(reply=lambda _: SpokenReply("Hello, I call about the boots."))
    runtime.start()
    runtime.set_line("hold")
    runtime.push(to_bytes(speech(20) + silence(40)))
    assert runtime.line == "person"  # their next long phrase is not mistaken for music


def test_a_late_hand_back_never_ends_the_next_takeover():
    runtime = make_runtime()
    runtime.start()
    first, second = object(), object()
    assert runtime.set_takeover(True, owner=first)
    releases = [threading.Event(), threading.Event()]
    flushes: list[threading.Event] = []

    class SlowSegmenter:
        def flush(self):
            # The operator's last phrase takes a while to close; each hand-back waits
            # for its own release.
            release = releases[len(flushes)]
            flushes.append(release)
            release.wait(2)

    runtime._operator_segmenter = SlowSegmenter()
    # The owner's "takeover:off" and its close each start a hand-back.
    hand_backs = [threading.Thread(target=runtime.set_takeover, args=(False,)) for _ in range(2)]
    for thread in hand_backs:
        thread.start()
    wait_for(lambda: flushes)
    time.sleep(0.1)  # the other hand-back reaches the takeover it would end
    releases[0].set()
    wait_for(lambda: not runtime.takeover)
    assert runtime.set_takeover(True, owner=second)  # another tab takes over
    releases[1].set()  # the delayed hand-back finishes only now
    for thread in hand_backs:
        thread.join(2)
    assert runtime.takeover is True
    assert runtime.mic_owner is second


def test_a_hand_back_scheduled_for_one_takeover_never_ends_the_next():
    runtime = make_runtime()
    runtime.start()
    first, second = object(), object()
    assert runtime.set_takeover(True, owner=first)
    # The owner's "takeover:off" fixes its takeover; its worker starts late.
    late = runtime.owned_takeover(first)
    assert late is not None
    assert runtime.owned_takeover(second) is None
    # The owner's close hands the call back first.
    closed = runtime.disconnect(first)
    assert closed == late
    runtime.set_takeover(False, epoch=closed)
    assert runtime.set_takeover(True, owner=second)  # another tab takes over
    runtime.set_takeover(False, epoch=late)  # the delayed worker finally runs
    assert runtime.takeover is True
    assert runtime.mic_owner is second
    runtime.set_takeover(False, epoch=runtime.owned_takeover(second))
    assert runtime.takeover is False


def test_hand_back_keeps_the_operators_last_phrase():
    remembered: list[tuple[str, str]] = []
    runtime = make_runtime(
        transcribe=lambda _: "Thanks, the assistant continues.",
        remember=lambda role, text: remembered.append((role, text)),
    )
    runtime.start()
    runtime.set_takeover(True)
    # The operator hands back while still speaking: no closing silence reached the segmenter.
    runtime.speak_operator(to_bytes(speech(20)))
    runtime.set_takeover(False)
    assert remembered == [("operator", "Thanks, the assistant continues.")]
    assert runtime.turns[-1]["role"] == "operator"


def test_a_reply_overtaken_by_the_operator_is_not_spoken():
    holder: dict[str, CallRuntime] = {}

    def reply(_text: str) -> SpokenReply:
        holder["runtime"].set_takeover(True)  # the operator takes over while the model thinks
        return SpokenReply("I will speak over the operator.", dtmf="1")

    runtime = make_runtime(reply=reply)
    holder["runtime"] = runtime
    pressed: list[str] = []
    runtime.send_dtmf = pressed.append
    runtime.start()
    runtime.poll()
    runtime.push(to_bytes(speech(20) + silence(40)))
    assert runtime.poll() == [] and pressed == []
    assert [turn["role"] for turn in runtime.turns] == ["user"]


def failed_job(sent: int):
    """A keypad job whose first ``sent`` digits played before the line rejected the next."""
    from concurrent.futures import Future

    from aidovox.telephony.ami import DtmfError

    def queue(keys: str) -> KeypadJob:
        future: Future = Future()
        future.set_exception(DtmfError(keys[:sent]))
        return KeypadJob(keys, future, sent=sent)

    return queue


def test_keypad_presses_count_only_the_digits_that_went_through():
    runtime = make_runtime(reply=lambda _: SpokenReply("", dtmf="12", line="ivr"))
    runtime.send_dtmf = failed_job(1)
    runtime.start()
    runtime.poll()
    runtime.push(to_bytes(speech(20) + silence(40)))
    assert runtime.turns[-1]["dtmf"] == "1"
    assert "do not press the digits already sent again" in runtime.coach_notes[-1]

    registry = RuntimeRegistry()
    registry.register("call-1", runtime)
    with pytest.raises(KeypadError) as error:
        registry.control("call-1", "dtmf", "34")
    assert error.value.sent == "3" and error.value.uncertain == ""
    assert runtime.coach_notes[-1] == "The operator: Only 3 of the keypad tones 34 went through."


def test_keypad_timeout_reports_the_uncertain_digit_and_stops_the_rest(monkeypatch):
    import threading
    import time

    import aidovox.telephony.runtime as module

    monkeypatch.setattr(module, "KEYPAD_SECONDS", 0.3)
    monkeypatch.setattr(module, "KEYPAD_DIGIT_SECONDS", 0)
    played: list[str] = []

    async def sender(_channel: str, digit: str) -> None:
        played.append(digit)
        if digit == "2":
            await asyncio.sleep(5)  # the line stops answering mid-sequence

    loop = asyncio.new_event_loop()
    thread = threading.Thread(target=loop.run_forever, daemon=True)
    thread.start()
    try:
        server = AudioSocketServer("127.0.0.1", 0, lambda _session: None, dtmf_sender=sender)
        runtime = make_runtime()
        runtime.send_dtmf = server._keypad("call-1", loop)
        result = runtime.send_keys("123")
        assert (result.sent, result.uncertain) == ("1", "2")
        time.sleep(0.1)
        assert played == ["1", "2"]  # the rest of the sequence never runs
    finally:
        loop.call_soon_threadsafe(loop.stop)
        thread.join(1)


def test_a_reply_that_lost_the_call_changes_no_call_state():
    holder: dict[str, CallRuntime] = {}

    def reply(_text: str) -> SpokenReply:
        holder["runtime"].set_takeover(True)
        return SpokenReply(
            "", True, dtmf="1", line="hold", outcome="resolved", alert="code", result={"a": 1}
        )

    runtime = make_runtime(reply=reply)
    holder["runtime"] = runtime
    pressed: list[str] = []
    runtime.send_dtmf = pressed.append
    runtime.start()
    runtime.poll()
    runtime.push(to_bytes(speech(20) + silence(40)))
    # A stale "hold" would start the hold timer and could end the call during the takeover.
    assert runtime.line != "hold" and runtime.hold_since is None
    assert runtime.outcome == "" and runtime.alerts == [] and runtime.result == {}
    assert pressed == [] and not runtime.end_reason


def test_keys_are_not_dispatched_for_a_turn_the_operator_took_over():
    runtime = make_runtime()
    pressed: list[str] = []
    runtime.send_dtmf = pressed.append
    runtime.start()
    epoch = runtime._epoch
    runtime.set_takeover(True)
    assert runtime.send_keys("1", epoch=epoch) is None and pressed == []
    assert runtime.send_keys("1").sent == "1"  # the operator's own keys still go


def run_keypad(sender, keys: str):
    """Send ``keys`` through the AudioSocket keypad queue on a background loop."""
    import threading

    loop = asyncio.new_event_loop()
    thread = threading.Thread(target=loop.run_forever, daemon=True)
    thread.start()
    try:
        server = AudioSocketServer("127.0.0.1", 0, lambda _session: None, dtmf_sender=sender)
        runtime = make_runtime()
        runtime.send_dtmf = server._keypad("call-1", loop)
        return runtime.send_keys(keys)
    finally:
        loop.call_soon_threadsafe(loop.stop)
        thread.join(1)


def test_a_rejected_digit_is_not_played_but_an_unanswered_one_may_be():
    from aidovox.telephony.ami import DtmfError

    def sender(uncertain: bool):
        async def send(_channel: str, digit: str) -> None:
            if digit == "2":
                raise DtmfError("", uncertain=uncertain)

        return send

    rejected = run_keypad(sender(False), "123")
    assert (rejected.sent, rejected.uncertain) == ("1", "")
    unknown = run_keypad(sender(True), "123")
    assert (unknown.sent, unknown.uncertain) == ("1", "2")


def test_keypad_progress_is_one_consistent_snapshot():
    job = KeypadJob("12")
    assert job.begin()
    job.played()
    assert job.begin()
    assert job.stop() == (1, True)  # the second digit is in flight when the wait ends
    job.played()  # a late confirmation after the snapshot changes nothing that was reported
    assert job.begin() is False  # and nothing more starts


def test_takeover_during_synthesis_cancels_the_assistants_hang_up():
    holder: dict[str, CallRuntime] = {}

    def synthesize(_text: str) -> array:
        holder["runtime"].set_takeover(True)  # the operator takes over while the goodbye renders
        return speech(5)

    runtime = make_runtime(reply=lambda _: SpokenReply("Goodbye.", True), synthesize=synthesize)
    holder["runtime"] = runtime
    runtime.start()
    runtime.poll()
    runtime.push(to_bytes(speech(20) + silence(40)))
    assert runtime.poll() == []
    assert runtime.take_frame() is None and not runtime.finished
    assert not runtime.end_reason


def test_takeover_cancels_a_hang_up_already_planned():
    runtime = make_runtime(reply=lambda _: SpokenReply("Goodbye.", True))
    runtime.start()
    runtime.poll()
    runtime.push(to_bytes(speech(20) + silence(40)))
    runtime.set_takeover(True)
    runtime.speak_operator(to_bytes(silence(2)))
    while runtime.take_frame() is not None:
        pass
    assert not runtime.finished


def test_hangup_on_hold_is_dropped_even_after_an_outcome():
    runtime = make_runtime()
    runtime.start()
    runtime.outcome = "resolved"
    runtime.result["status"] = "in transit"
    runtime.set_line("hold")
    summary = runtime.summary()
    assert summary["outcome"] == "dropped" and summary["result"] == {"status": "in transit"}


def test_operator_audio_backlog_stays_short():
    runtime = make_runtime()
    runtime.set_takeover(True)
    runtime.speak_operator(to_bytes(silence(200)))
    assert len(runtime.poll()) == 50


def test_live_text_shows_speech_in_progress():
    runtime = make_runtime(transcribe=lambda audio: f"{len(audio)} samples")
    registry = RuntimeRegistry()
    registry.register("call-1", runtime)
    runtime.push(to_bytes(speech(70)))
    assert runtime.partial == ""  # off by default: no extra recognition requests
    assert registry.control("call-1", "live_text", "on") is True
    runtime.push(to_bytes(speech(5)))
    wait_for(lambda: runtime.partial != "")
    assert runtime.status()["partial"].endswith("samples")
    # The finished utterance replaces the text in progress.
    runtime.push(to_bytes(silence(40)))
    assert runtime.partial == "" and runtime.turns[0]["role"] == "user"


def test_call_runtime_reports_the_assistants_outcome_and_result():
    replies = iter(
        [
            SpokenReply("One moment.", result={"case_number": "A-100"}),
            SpokenReply(
                "Thank you, goodbye.",
                end_call=True,
                outcome="callback_promised",
                result={"deadline": "Friday"},
            ),
        ]
    )
    runtime = make_runtime(reply=lambda _: next(replies))
    runtime.start()
    runtime.push(to_bytes(speech(20) + silence(40)))
    assert runtime.status()["outcome"] == "" and runtime.status()["result"] == {
        "case_number": "A-100"
    }
    runtime.poll()
    runtime._echo_until = 0
    runtime.push(to_bytes(speech(20) + silence(40)))
    assert runtime.turns[-1]["outcome"] == "callback_promised"
    summary = runtime.summary()
    assert summary["outcome"] == "callback_promised" and summary["end_reason"] == "assistant"
    assert summary["result"] == {"case_number": "A-100", "deadline": "Friday"}
    assert summary["turns"] == 2


def test_call_runtime_outcome_falls_back_to_how_the_call_ended():
    silent = make_runtime()
    silent.start()
    assert silent.summary()["outcome"] == "silent"
    assert silent.summary()["end_reason"] == "hangup"

    talked = make_runtime()
    talked.start()
    talked.push(to_bytes(speech(20) + silence(40)))
    assert talked.summary()["outcome"] == "hung_up"
    talked.stop()
    assert talked.summary()["outcome"] == "stopped"
    assert talked.summary()["end_reason"] == "operator"

    clock = Clock()
    limited = make_runtime(clock=clock, max_seconds=10)
    limited.start()
    clock.now = 11
    limited.push(to_bytes(silence(1)))
    assert limited.finished and limited.summary()["outcome"] == "time_limit"

    held = make_runtime(
        clock=clock, reply=lambda _: SpokenReply("", line="hold"), max_hold_seconds=5
    )
    held.start()
    held.push(to_bytes(speech(20) + silence(40)))
    clock.now = 30
    held.push(to_bytes(silence(1)))
    assert held.summary()["outcome"] == "hold_limit"

    # An unknown code from the assistant never becomes the outcome.
    odd = make_runtime(reply=lambda _: SpokenReply("ok", outcome="made_up"))
    odd.start()
    odd.push(to_bytes(speech(20) + silence(40)))
    assert odd.outcome == "" and "outcome" not in odd.turns[-1]


def test_call_runtime_hangs_up_on_a_survey_without_a_goodbye():
    runtime = make_runtime(
        reply=lambda _: SpokenReply(
            "", end_call=True, line="survey", outcome="resolved", result={"survey": "declined"}
        )
    )
    runtime.start()
    runtime.push(to_bytes(speech(20) + silence(40)))
    assert runtime.turns[0]["line"] == "survey" and runtime.status()["line"] == "survey"
    assert runtime.take_frame() is None and runtime.finished
    assert runtime.summary()["outcome"] == "resolved"
    assert runtime.summary()["result"] == {"survey": "declined"}


def test_runtime_registry_passes_the_outcome_to_the_dial():
    ended: list[tuple] = []

    class Dial:
        key = "call-1"
        connected = False

        def end(self, *args):
            ended.append(args)

    registry = RuntimeRegistry()
    registry.dial = Dial()
    registry.register("call-1", make_runtime())
    registry.drop("call-1", "resolved")
    assert ended == [("finished", "resolved")]


def test_voice_call_runtime_reads_outcome_and_result_from_the_model():
    voice = KeypadVoice(
        [
            json.dumps(
                {
                    "text": "Thanks, goodbye.",
                    "end_call": True,
                    "outcome": "resolved",
                    "result": {
                        "case_number": 4417,
                        "staff_name": "Anna",
                        "offers": ["10% off", {"bad": 1}, ""],
                        "confirmed": True,
                        "Bad Key": "x",
                        "empty": "  ",
                        "secret": "code 555-0100",
                    },
                }
            )
        ]
    )
    guard = SimpleNamespace(apply=lambda text: text.replace("555-0100", "[скрыто]"))
    reply = VoiceCallRuntime(voice, "account", guard=guard).factory(None).reply("Done.")
    assert reply.outcome == "resolved" and reply.end_call
    assert reply.result == {
        "case_number": "4417",
        "staff_name": "Anna",
        "offers": ["10% off"],
        "confirmed": True,
        "secret": "code [скрыто]",
    }
    prompt = voice.messages[0][0]["content"]
    assert '"outcome"' in prompt and '"survey"' in prompt


def test_voice_call_runtime_rates_a_survey_beyond_the_menu_limit():
    replies = [json.dumps({"text": "", "dtmf": "1"})] * 3 + [
        json.dumps({"text": "", "dtmf": "5", "line": "survey"}),
        json.dumps({"text": "", "dtmf": "4"}),
    ]
    runtime = VoiceCallRuntime(KeypadVoice(replies), "account").factory(None)
    sent: list[str] = []
    runtime.send_dtmf = sent.append
    for _ in replies:
        runtime.push(to_bytes(speech(20) + silence(40)))
    # The menu budget is spent; a rating survey has its own few presses.
    assert sent == ["1", "1", "1", "5"]


def test_voice_call_runtime_only_hangs_up_silently_on_a_survey():
    replies = [
        json.dumps({"text": "", "end_call": True, "line": "person"}),
        json.dumps({"text": "", "end_call": True, "line": "survey"}),
    ]
    runtime = VoiceCallRuntime(KeypadVoice(replies), "account").factory(None)
    assert runtime.reply("Anything else?").end_call is False
    assert runtime.reply("Please rate us from 1 to 5.").end_call is True


def test_operator_alerts_reach_the_status_the_transcript_and_the_summary():
    voice = KeypadVoice(
        [
            json.dumps(
                {
                    "text": "One moment, please.",
                    "line": "person",
                    "alert": "code",
                    "note": "They ask for the SMS code.",
                }
            ),
            json.dumps({"text": "", "line": "hold", "alert": "made_up"}),
            json.dumps({"text": "", "line": "person", "alert": "holder"}),
        ]
    )
    runtime = VoiceCallRuntime(voice, "account").factory(None)
    runtime.start()
    assert runtime.status()["alert"] is None
    runtime.push(to_bytes(speech(20) + silence(40)))
    alert = runtime.status()["alert"]
    assert alert["code"] == "code" and alert["seq"] == 1
    assert alert["note"] == "They ask for the SMS code."
    assert runtime.turns[-1]["alert"] == "code"
    runtime.poll()
    runtime._echo_until = 0
    runtime.push(to_bytes(speech(20) + silence(40)))
    # An unknown code is ignored; the previous alert stays.
    assert runtime.status()["alert"]["seq"] == 1 and "alert" not in runtime.turns[-1]
    runtime.poll()
    runtime._echo_until = 0
    runtime.push(to_bytes(speech(20) + silence(40)))
    # A silent reply with an alert is still recorded for the operator.
    assert runtime.turns[-1] == {"role": "agent", "text": "", "turn": 2, "alert": "holder"}
    assert runtime.status()["alert"]["code"] == "holder"
    assert runtime.summary()["alerts"] == ["code", "holder"]


def test_malformed_codes_in_the_model_reply_are_ignored():
    reply = json.dumps(
        {"text": "One moment.", "alert": [], "outcome": {"x": 1}, "line": ["person"]}
    )
    runtime = VoiceCallRuntime(KeypadVoice([reply]), "account").factory(None)
    spoken = runtime.reply("Hello?")
    assert (spoken.text, spoken.alert, spoken.outcome, spoken.line) == ("One moment.", "", "", "")


def test_voice_call_runtime_hangs_up_on_voicemail_and_closed_recordings():
    replies = [
        json.dumps({"text": "", "end_call": True, "line": "ivr", "outcome": "voicemail"}),
        json.dumps(
            {
                "text": "",
                "end_call": True,
                "line": "ivr",
                "outcome": "closed",
                "result": {"hours": "Mon-Fri 9-18"},
            }
        ),
        json.dumps({"text": "", "end_call": True, "line": "ivr", "outcome": "resolved"}),
    ]
    runtime = VoiceCallRuntime(KeypadVoice(replies), "account").factory(None)
    voicemail = runtime.reply("Please leave a message after the tone.")
    assert voicemail.end_call and voicemail.outcome == "voicemail"
    closed = runtime.reply("Our office is closed. We are open Monday to Friday, 9 to 6.")
    assert closed.end_call and closed.result == {"hours": "Mon-Fri 9-18"}
    # Other outcomes still need a goodbye to end the call.
    assert runtime.reply("Done.").end_call is False


def test_call_runtime_ends_after_a_voicemail_greeting():
    runtime = make_runtime(
        reply=lambda _: SpokenReply("", end_call=True, line="ivr", outcome="voicemail")
    )
    runtime.start()
    runtime.push(to_bytes(speech(20) + silence(40)))
    assert runtime.take_frame() is None and runtime.finished
    summary = runtime.summary()
    assert summary["outcome"] == "voicemail" and summary["end_reason"] == "assistant"


def test_hold_music_skips_speech_recognition_but_speech_does_not():
    heard: list[int] = []
    clock = Clock()

    def transcribe(utterance):
        heard.append(len(utterance))
        return "music"

    runtime = make_runtime(
        clock=clock, transcribe=transcribe, reply=lambda _: SpokenReply("", line="hold")
    )
    runtime.start()
    runtime.push(to_bytes(speech(20) + silence(40)))  # "please hold"
    assert runtime.line == "hold" and len(heard) == 1
    music = speech(300) + silence(40)
    runtime.push(to_bytes(music))  # the first music-like sound is still checked
    assert len(heard) == 2
    for _ in range(3):
        clock.now += 5
        runtime.push(to_bytes(music))
    assert len(heard) == 2 and runtime.status()["music_skipped"] == 3
    # A short greeting after a transfer is dense too, but it is a person.
    runtime.push(to_bytes(speech(110) + silence(40)))
    assert heard.pop() and runtime.status()["music_skipped"] == 3
    # Words with gaps between them always reach speech recognition.
    words = array("h")
    for _ in range(10):
        words.extend(speech(8) + silence(3))
    runtime.push(to_bytes(words + silence(40)))
    assert len(heard) == 3
    # Once a minute a music-like sound is checked again for announcements.
    clock.now += 60
    runtime.push(to_bytes(music))
    assert len(heard) == 4


def test_quiet_share_ignores_trailing_silence():
    frame = FRAME_SAMPLES
    assert quiet_share(speech(50) + silence(20), frame, 400) == 0
    gaps = array("h")
    for _ in range(5):
        gaps.extend(speech(4) + silence(2))
    assert quiet_share(gaps, frame, 400) > 0.25


def test_a_hangup_during_a_hold_is_a_dropped_call():
    runtime = make_runtime(reply=lambda _: SpokenReply("", line="hold"))
    runtime.start()
    runtime.push(to_bytes(speech(20) + silence(40)))
    assert runtime.summary()["outcome"] == "dropped"


def make_paused_call(answers: list[str]):
    """A voice call whose other side may go on talking while the model answers."""
    voice = FakeVoice()
    heard = iter(["I would recommend", "a custom insole"])
    voice.transcribe = lambda *_args: next(heard)
    meanwhile: list[bytes] = []

    def chat(_account: str, messages: list[dict[str, str]]) -> str:
        voice.messages.append([dict(message) for message in messages])
        while meanwhile:
            runtime.hear(meanwhile.pop())
        return answers.pop(0)

    voice.chat = chat
    runtime = VoiceCallRuntime(voice, "account").factory(None)
    runtime.start()
    runtime.poll()
    return runtime, voice, meanwhile


def push_frames(runtime: CallRuntime, values: array) -> None:
    for start in range(0, len(values), FRAME_SAMPLES):
        runtime.push(to_bytes(values[start : start + FRAME_SAMPLES]))


def lines(runtime: CallRuntime) -> list[tuple[str, str]]:
    return [(turn["role"], turn["text"]) for turn in runtime.turns]


def test_reply_waits_when_the_other_side_only_paused():
    runtime, voice, meanwhile = make_paused_call(['{"text": "Sorry?"}', '{"text": "Ok"}'])
    phrase = speech(20) + silence(30)
    runtime.hear(to_bytes(speech(20)))
    meanwhile.append(to_bytes(speech(20)))
    push_frames(runtime, phrase)
    assert runtime.poll() == []
    assert lines(runtime) == [("user", "I would recommend")]
    push_frames(runtime, phrase)
    whole = "I would recommend a custom insole"
    assert lines(runtime) == [("user", whole), ("agent", "Ok")]
    assert [m["content"] for m in voice.messages[-1] if m["role"] == "user"] == [whole]
    assert runtime.poll()


def test_held_back_phrase_is_answered_when_no_other_phrase_follows():
    runtime, _voice, meanwhile = make_paused_call(['{"text": "One"}', '{"text": "Two"}'])
    runtime.hear(to_bytes(speech(20)))
    clicks = (speech(1) + silence(35)) * 11 + silence(40)  # each is too short for an utterance
    meanwhile += [to_bytes(speech(1))] * 11
    push_frames(runtime, speech(20) + silence(30))
    push_frames(runtime, clicks)
    assert lines(runtime) == [("user", "I would recommend"), ("agent", "Two")]


def test_silent_reply_is_not_held_back():
    runtime, _voice, meanwhile = make_paused_call(['{"text": "", "line": "hold"}'])
    runtime.hear(to_bytes(speech(20)))
    meanwhile.append(to_bytes(speech(20)))
    push_frames(runtime, speech(20) + silence(30))
    assert runtime.line == "hold"


def test_unfinished_phrase_reaches_the_final_report():
    runtime, voice, meanwhile = make_paused_call(['{"text": "One"}', '{"outcome": "resolved"}'])
    runtime.turns.append({"role": "agent", "text": "Hello", "turn": 0})
    runtime.hear(to_bytes(speech(20)))
    meanwhile.append(to_bytes(speech(20)))
    push_frames(runtime, speech(20) + silence(30))
    runtime.stop("hangup")
    runtime.complete_report()
    assert "I would recommend" in json.dumps(voice.messages[-1])


def test_constant_noise_cannot_hold_replies_back_forever():
    runtime = make_runtime()
    runtime.hear(to_bytes(speech(20)))
    assert runtime.continuing()
    runtime._held_replies = 5
    assert not runtime.continuing()


def test_server_keeps_listening_while_a_reply_is_prepared():
    noticed = threading.Event()

    def reply(_text: str) -> SpokenReply:
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            if runtime.continuing():
                noticed.set()
                return SpokenReply("", held_back=True)
            time.sleep(0.01)
        return SpokenReply("too early")

    runtime = make_runtime(reply=reply)

    async def scenario() -> None:
        server = AudioSocketServer("127.0.0.1", 0, lambda _session: runtime)
        await server.start()
        port = server.sockets[0].getsockname()[1]
        _reader, writer = await asyncio.open_connection("127.0.0.1", port)
        writer.write(encode_frame(TYPE_UUID, bytes(16)))
        for frame in [speech(1)] * 20 + [silence(1)] * 30:
            writer.write(encode_frame(TYPE_PCM_8K, to_bytes(frame)))
        await writer.drain()
        await asyncio.sleep(0.3)
        for _ in range(20):
            writer.write(encode_frame(TYPE_PCM_8K, to_bytes(speech(1))))
        await writer.drain()
        await asyncio.to_thread(noticed.wait, 4)
        writer.write(encode_frame(TYPE_TERMINATE))
        await writer.drain()
        writer.close()
        await server.stop()

    asyncio.run(scenario())
    assert noticed.is_set()


def test_a_goal_check_that_hangs_is_reported_and_the_call_is_saved(monkeypatch):
    monkeypatch.setattr("aidovox.telephony.runtime.REPORT_SECONDS", 0.05)
    release, saved = threading.Event(), []

    def judge(outcome: str):
        release.wait(3)
        return outcome, []

    runtime = make_runtime(judge=judge)
    runtime.turns.append({"role": "user", "text": "Hello", "turn": 1})

    async def scenario() -> None:
        done = asyncio.Event()

        def finish(_turns, summary) -> None:
            saved.append(summary)
            done.set()

        runtime.on_finish = finish
        server = AudioSocketServer("127.0.0.1", 0, lambda _session: runtime)
        await server.start()
        port = server.sockets[0].getsockname()[1]
        _reader, writer = await asyncio.open_connection("127.0.0.1", port)
        writer.write(encode_frame(TYPE_UUID, bytes(16)) + encode_frame(TYPE_TERMINATE))
        await writer.drain()
        await asyncio.wait_for(done.wait(), 3)
        release.set()
        writer.close()
        await server.stop()

    asyncio.run(scenario())
    assert saved[0]["goal_check"] == "failed" and "criteria" not in saved[0]


def make_streaming_call(pieces, guard=None, reply_samples=9600):
    """A voice call whose model writes its reply piece by piece."""
    voice = FakeVoice()
    voice.spoken = []

    def chat_stream(_account: str, _messages: list[dict[str, str]]):
        yield from pieces(runtime, voice) if callable(pieces) else pieces

    def synthesize(_account: str, text: str, _fmt: str) -> bytes:
        voice.spoken.append(text)
        return samples([1000] * reply_samples).tobytes()

    voice.chat_stream, voice.synthesize = chat_stream, synthesize
    runtime = VoiceCallRuntime(voice, "account", guard=guard).factory(None)
    runtime.greeting_pending = False
    runtime.start()
    runtime.poll()
    return runtime, voice


def test_first_sentence_plays_while_the_rest_is_written():
    played = []

    def pieces(runtime, _voice):
        yield '{"text": "Good morning to everyone. '
        yield "And"
        wait_for(lambda: runtime._outgoing)
        played.append(bool(runtime._outgoing))
        yield ' one more question?", "end_call": false, "line": "person"}'

    runtime, voice = make_streaming_call(pieces)
    push_frames(runtime, speech(20) + silence(30))
    assert played == [True]
    assert voice.spoken == ["Good morning to everyone. ", "And one more question?"]
    whole = "Good morning to everyone. And one more question?"
    assert lines(runtime)[-1] == ("agent", whole)
    assert runtime.line == "person"
    assert not runtime.finished


def test_streamed_goodbye_ends_the_call_after_it_is_played():
    runtime, _voice = make_streaming_call(['{"text": "Thank you, goodbye!", "end_', 'call": true}'])
    push_frames(runtime, speech(20) + silence(30))
    records = []
    while not runtime.finished:
        runtime.take_frame(session_id="call", report=records.append)
    assert records[0]["end_call"] is True
    assert records[0]["llm_ms"] >= 0


@pytest.mark.parametrize("reply_samples", [0, 100, 2400])
def test_short_streamed_reply_does_not_block_the_call(reply_samples: int):
    runtime, voice = make_streaming_call(
        ['{"text": "Yes.", "end_', 'call": false}'], reply_samples=reply_samples
    )
    turn = threading.Thread(target=push_frames, args=(runtime, speech(20) + silence(30)))
    turn.daemon = True
    turn.start()
    turn.join(5)
    assert not turn.is_alive()
    assert voice.spoken == ["Yes."]
    assert lines(runtime)[-1] == ("agent", "Yes.")


def test_takeover_before_the_first_sound_leaves_no_agent_turn():
    def pieces(runtime, voice):
        yield '{"text": "Good morning to everyone. And'
        wait_for(lambda: voice.spoken)
        yield ' more", "end_call": false}'

    runtime, voice = make_streaming_call(pieces)
    synthesize = voice.synthesize

    def taken_over(*args) -> bytes:
        runtime.set_takeover(True)
        return synthesize(*args)

    voice.synthesize = taken_over
    push_frames(runtime, speech(20) + silence(30))
    assert lines(runtime) == [("user", "hello there")]


def test_call_length_does_not_include_the_final_report():
    now = [100.0]
    runtime = make_runtime(clock=lambda: now[0])
    runtime.start()
    now[0] = 160.0

    def report():
        now[0] = 175.0
        return "resolved", {}

    runtime._report = report
    runtime.turns.append({"role": "agent", "text": "Good morning"})
    runtime.complete_report()
    assert runtime.summary()["seconds"] == 60
    assert runtime.summary()["outcome"] == "resolved"


def test_streamed_reply_waits_when_the_other_side_goes_on():
    def pieces(runtime, _voice):
        runtime.hear(to_bytes(speech(20)))
        yield '{"text": "Good morning to everyone.", '
        yield '"end_call": false}'

    runtime, voice = make_streaming_call(pieces)
    runtime.hear(to_bytes(speech(20)))
    push_frames(runtime, speech(20) + silence(30))
    assert voice.spoken == []
    assert lines(runtime) == [("user", "hello there")]


def test_streamed_reply_never_speaks_a_protected_value_across_sentences():
    guard = DisclosureGuard(["Flat 5. Ring twice"])
    text = '{"text": "The address you need is Flat 5. Ri'
    runtime, voice = make_streaming_call([text, 'ng twice", "end_call": false}'], guard)
    push_frames(runtime, speech(20) + silence(30))
    assert "Flat" not in "".join(voice.spoken)
    assert "Flat" not in lines(runtime)[-1][1]


def test_broken_stream_keeps_what_was_already_said():
    def pieces(_runtime, _voice):
        yield '{"text": "Good morning to everyone. And'
        raise ConnectionError

    runtime, voice = make_streaming_call(pieces)
    push_frames(runtime, speech(20) + silence(30))
    assert voice.spoken == ["Good morning to everyone. "]
    assert lines(runtime)[-1] == ("agent", "Good morning to everyone.")


def test_takeover_during_a_streamed_reply_keeps_its_spoken_beginning():
    def pieces(runtime, _voice):
        yield '{"text": "Good morning to everyone. And'
        wait_for(lambda: runtime._outgoing)
        runtime.set_takeover(True)
        yield ' more", "end_call": true, "outcome": "resolved"}'

    runtime, _voice = make_streaming_call(pieces)
    push_frames(runtime, speech(20) + silence(30))
    assert lines(runtime)[-1] == ("agent", "Good morning to everyone.")
    assert runtime.outcome == ""
    assert not runtime._ending


def test_audio_heard_while_speaking_is_dropped_on_arrival():
    runtime = make_runtime()
    runtime.start()
    assert runtime.hear(to_bytes(speech(1)))
    runtime._speak("hello")
    assert not runtime.hear(to_bytes(speech(20)))
    assert not runtime.continuing()


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ('{"text": "One. Two', ("One. ", False)),
        ('{"text": "At 10.30 or', ("", False)),
        ('{"text": "Well, it is for the boots, that', ("Well, it is for the boots, ", False)),
        ('{"text": "Yes, thank you', ("", False)),
        ('{"text": "One \\"two\\"", "no', ('One "two"', True)),
        ('{"text": "Cut \\u04', ("", False)),
        ('{"dtmf": "3", "text": "One. Two', ("", False)),
        ("One. Two", ("", False)),
    ],
)
def test_ready_speech_gives_whole_sentences_only(raw: str, expected: tuple[str, bool]):
    assert ready_speech(raw) == expected


def make_failing_call(**overrides):
    """A call with stock phrases whose services can be told to fail."""
    failing: set[str] = set()

    def service(name: str, result):
        def call(*_args):
            if name in failing:
                raise VoiceError(f"{name}_failed")
            return result

        return call

    runtime = make_runtime(
        transcribe=service("stt", "hello"),
        reply=service("llm", SpokenReply("hi", line="person")),
        phrases=lambda kind: f"<{kind}>",
        **overrides,
    )
    runtime.start()
    runtime.line = "person"
    return runtime, failing


def say_phrase(runtime: CallRuntime) -> None:
    runtime.poll()
    runtime._echo_until = 0
    push_frames(runtime, speech(20) + silence(30))


@pytest.mark.parametrize("part", ["stt", "llm"])
def test_failed_service_asks_to_repeat_and_alerts_the_operator(part: str):
    runtime, failing = make_failing_call()
    failing.add(part)
    say_phrase(runtime)
    assert lines(runtime)[-1] == ("agent", "<repeat>")
    assert runtime.poll()
    assert runtime.alert["code"] == "service"
    assert runtime.alert["note"] == f"{part}_failed"
    failing.clear()
    say_phrase(runtime)
    assert lines(runtime)[-1] == ("agent", "hi")
    assert runtime.alerts == ["service"]
    assert not runtime.finished


def test_call_ends_politely_after_three_failures_in_a_row():
    runtime, failing = make_failing_call()
    failing.add("llm")
    for _ in range(3):
        say_phrase(runtime)
    assert lines(runtime)[-1] == ("agent", "<failure>")
    while not runtime.finished:
        runtime.take_frame()
    assert runtime.summary()["outcome"] == "service_failure"
    assert runtime.alerts == ["service"]


def test_failure_on_hold_stays_silent():
    runtime, failing = make_failing_call()
    runtime.line = "hold"
    failing.add("llm")
    say_phrase(runtime)
    assert runtime.poll() == []
    assert runtime.alerts == ["service"]


def test_goodbye_that_cannot_be_spoken_still_ends_the_call():
    def broken(_text: str) -> array:
        raise VoiceError("tts_failed")

    runtime = make_runtime(reply=lambda _: SpokenReply("bye", True), synthesize=broken)
    runtime.start()
    push_frames(runtime, speech(20) + silence(30))
    runtime.take_frame()
    assert runtime.finished
    assert runtime.end_reason == "assistant"


def test_slow_reply_is_preceded_by_a_notice(monkeypatch):
    monkeypatch.setattr("aidovox.telephony.runtime.WAIT_NOTICE_SECONDS", 0.01)
    noticed = []

    def reply(_text: str) -> str:
        wait_for(lambda: runtime._outgoing)
        noticed.append(len(runtime._outgoing))
        return "hi"

    runtime = make_runtime(reply=reply, phrases=lambda kind: kind)
    runtime.start()
    runtime.line = "person"
    push_frames(runtime, speech(20) + silence(30))
    assert noticed[0] > 0
    assert len(runtime.poll()) > noticed[0]


def test_no_notice_while_the_other_side_is_talking():
    runtime = make_runtime(phrases=lambda kind: kind)
    runtime.start()
    runtime.line = "person"
    runtime.hear(to_bytes(speech(20)))
    runtime._say_wait()
    assert runtime.poll() == []


def test_recognition_starts_before_the_phrase_is_over():
    heard: list[array] = []

    def transcribe(audio: array) -> str:
        heard.append(audio)
        return f"phrase {len(heard)}"

    runtime = make_runtime(transcribe=transcribe, early_transcription=True)
    runtime.start()
    push_frames(runtime, speech(20) + silence(13))
    wait_for(lambda: heard)
    assert runtime.turns == []
    push_frames(runtime, silence(20))
    assert len(heard) == 1
    assert lines(runtime)[0] == ("user", "phrase 1")


def test_early_recognition_is_discarded_when_the_phrase_goes_on():
    heard: list[array] = []

    def transcribe(audio: array) -> str:
        heard.append(audio)
        return str(len(audio))

    runtime = make_runtime(transcribe=transcribe, early_transcription=True)
    runtime.start()
    push_frames(runtime, speech(20) + silence(14) + speech(20) + silence(30))
    wait_for(lambda: len(heard) == 2)
    assert len(heard) == 2
    assert lines(runtime)[0] == ("user", str(max(len(audio) for audio in heard)))


def test_reply_is_dropped_until_its_first_sound():
    """They go on after the text is ready, while its first sound is being synthesized."""
    runtime, voice = make_streaming_call(
        ['{"text": "Good morning to everyone.", "end_call": true}']
    )
    synthesize = voice.synthesize

    def slow(*args) -> bytes:
        if len(voice.spoken) == 0:
            runtime.hear(to_bytes(speech(20)))
        return synthesize(*args)

    voice.synthesize = slow
    runtime.hear(to_bytes(speech(20)))
    push_frames(runtime, speech(20) + silence(30))
    assert runtime.poll() == []
    assert lines(runtime) == [("user", "hello there")]
    assert not runtime._ending
    push_frames(runtime, speech(20) + silence(30))
    assert lines(runtime)[-1] == ("agent", "Good morning to everyone.")
    assert runtime.poll()


def interrupted_voice(interrupt, **options):
    """A call whose replies come in two parts, with ``interrupt(runtime)`` between them."""

    def stream(_text):
        yield array("h", [500] * 24000)
        interrupt(runtime)
        yield array("h", [500] * 24000)

    runtime = CallRuntime(
        transcribe=lambda _: "Hello.",
        reply=lambda _: "A long reply in two parts.",
        synthesize=lambda _: array("h"),
        synthesize_stream=stream,
        **options,
    )
    return runtime


def pause_and_resume(runtime):
    runtime.pause()
    runtime.resume()


def take_over_and_hand_back(runtime):
    runtime.set_takeover(True)
    runtime.set_takeover(False)


def test_a_quick_pause_and_resume_does_not_continue_the_phrase():
    interrupts = [pause_and_resume, lambda _: None]
    runtime = interrupted_voice(lambda runtime: interrupts.pop(0)(runtime))
    phrase = array("h", [900] * 1600)
    runtime._take_turn(phrase)
    assert runtime.take_frame() is None
    runtime._take_turn(phrase)  # the pause concerns only the reply it cut
    assert len(runtime.poll()) == 100


@pytest.mark.parametrize("interrupt", [pause_and_resume, take_over_and_hand_back])
@pytest.mark.parametrize("begin", ["start", "greet"])
def test_an_interrupted_greeting_does_not_continue(interrupt, begin):
    runtime = interrupted_voice(interrupt, greeting="Hello, this is the assistant.")
    if begin == "start":
        runtime.start(drain=False)
    else:
        runtime.greeting_pending = True
        runtime.greet()
    assert runtime.take_frame() is None


def ending_call(kind):
    """A call the assistant is about to end: with a goodbye, silently or after failures."""

    def reply(_text):
        if kind == "failures":
            raise RuntimeError("service down")
        return SpokenReply("" if kind == "silent" else "Goodbye.", end_call=True)

    runtime = CallRuntime(
        transcribe=lambda _: "Hello.",
        reply=reply,
        synthesize=lambda _: array("h", [500] * 24000),
        phrases=lambda _: "One moment.",
    )
    runtime.line = "person"
    return runtime


@pytest.mark.parametrize("kind", ["goodbye", "silent", "failures"])
@pytest.mark.parametrize("step_in", [CallRuntime.pause, lambda call: call.set_takeover(True)])
def test_stepping_in_cancels_the_planned_hang_up(kind, step_in):
    runtime = ending_call(kind)
    for _ in range(MAX_FAILURES if kind == "failures" else 1):
        runtime._turn(array("h", [900] * 1600))
    assert runtime._ending
    step_in(runtime)
    assert runtime.take_frame() is None
    assert not runtime.finished
    assert runtime.end_reason == ""


@pytest.mark.parametrize("answer", ["Goodbye.", ""])
def test_a_goodbye_decided_during_a_pause_does_not_end_the_call(answer):
    def reply(_text):
        runtime.pause()
        return SpokenReply(answer, end_call=True)

    runtime = CallRuntime(
        transcribe=lambda _: "Hello.",
        reply=reply,
        synthesize=lambda _: array("h", [500] * 24000),
    )
    runtime._take_turn(array("h", [900] * 1600))
    runtime.resume()
    assert runtime.take_frame() is None
    assert not runtime.finished


@pytest.mark.parametrize("fails", [False, True])
def test_a_goodbye_cut_by_a_quick_pause_does_not_end_the_call(fails):
    def interrupt(runtime):
        pause_and_resume(runtime)
        if fails:
            raise RuntimeError("voice down")

    runtime = interrupted_voice(interrupt)
    runtime.reply = lambda _: SpokenReply("Goodbye and thank you.", end_call=True)
    runtime._turn(array("h", [900] * 1600))
    assert runtime.take_frame() is None
    assert not runtime.finished


@pytest.mark.parametrize("step_in", [CallRuntime.pause, pause_and_resume, take_over_and_hand_back])
def test_stepping_in_while_giving_up_does_not_end_the_call(step_in):
    runtime = ending_call("failures")
    say, said = runtime._say_phrase, []

    def say_then_step_in(kind, **options):
        say(kind, **options)
        said.append(kind)
        if kind == "failure":
            step_in(runtime)

    runtime._say_phrase = say_then_step_in
    phrase = array("h", [900] * 1600)
    for _ in range(MAX_FAILURES):
        runtime._turn(phrase)
    runtime.resume()
    assert runtime.take_frame() is None
    assert not runtime.finished
    runtime._turn(phrase)  # failures are counted anew
    assert said == ["repeat"] * (MAX_FAILURES - 1) + ["failure", "repeat"]


def test_a_goodbye_that_fails_during_an_earlier_pause_does_not_end_the_call():
    def transcribe(_audio):
        runtime.pause()
        return "Hello."

    def synthesize(_text):
        raise RuntimeError("voice down")

    runtime = CallRuntime(
        transcribe=transcribe,
        reply=lambda _: SpokenReply("Goodbye.", end_call=True),
        synthesize=synthesize,
    )
    runtime._turn(array("h", [900] * 1600))
    assert runtime.take_frame() is None
    assert not runtime.finished


def test_a_goodbye_spoken_while_written_is_cut_by_a_pause():
    def reply(_text):
        runtime.say("Thank you. ")
        assert runtime.went_ahead()
        pause_and_resume(runtime)
        return SpokenReply("Thank you. Goodbye.", end_call=True)

    runtime = CallRuntime(
        transcribe=lambda _: "Hello.",
        reply=reply,
        synthesize=lambda _: array("h", [500] * 24000),
    )
    runtime._turn(array("h", [900] * 1600))
    assert runtime.take_frame() is None
    assert not runtime.finished


def test_a_silent_end_decided_after_a_pause_was_over_ends_the_call():
    runtime = ending_call("silent")
    decide = runtime.reply

    def reply(text):
        pause_and_resume(runtime)
        return decide(text)

    runtime.reply = reply
    runtime._turn(array("h", [900] * 1600))
    assert runtime.take_frame() is None
    assert runtime.finished
