"""What the call does when recognition, the model or the voice fails."""

from __future__ import annotations

from array import array

import pytest
from support.scripted_call import CallRuntime

from aidovox.telephony.audiosocket import FRAME_SAMPLES
from aidovox.telephony.runtime import SpokenReply
from aidovox.voice.contracts import VoiceError

PHRASE = array("h", [6000] * (FRAME_SAMPLES * 20) + [0] * (FRAME_SAMPLES * 30))


def make_runtime(**overrides) -> CallRuntime:
    defaults = dict(
        transcribe=lambda _: "hello",
        reply=lambda _: "hi",
        synthesize=lambda _: array("h", [1000] * 8000),
    )
    defaults.update(overrides)
    return CallRuntime(**defaults)


def push_frames(runtime: CallRuntime, values: array) -> None:
    for start in range(0, len(values), FRAME_SAMPLES):
        runtime.push(values[start : start + FRAME_SAMPLES].tobytes())


def lines(runtime: CallRuntime) -> list[tuple[str, str]]:
    return [(turn["role"], turn["text"]) for turn in runtime.turns]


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
    push_frames(runtime, PHRASE)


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
    push_frames(runtime, PHRASE)
    runtime.take_frame()
    assert runtime.finished
    assert runtime.end_reason == "assistant"
