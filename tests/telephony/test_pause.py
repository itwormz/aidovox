"""What a pause cuts, cancels and leaves for the assistant to say after it."""

from __future__ import annotations

from array import array

import pytest
from support.scripted_call import CallRuntime, now

from aidovox.telephony.audiosocket import FRAME_SAMPLES
from aidovox.telephony.runtime import MAX_FAILURES, SpokenReply

PHRASE = array("h", [900] * 1600)
SPOKEN = array("h", [6000] * (FRAME_SAMPLES * 20) + [0] * (FRAME_SAMPLES * 40)).tobytes()


def make_runtime(**overrides) -> CallRuntime:
    options = {
        "transcribe": lambda _: "hello",
        "reply": lambda _: "hi",
        "synthesize": lambda _: array("h", [1000] * 8000),
    }
    return CallRuntime(**{**options, **overrides})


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
    runtime.take_over()
    now(runtime.hand_back())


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
@pytest.mark.parametrize("step_in", [CallRuntime.pause, lambda call: call.take_over()])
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

    async def say_then_step_in(kind, **options):
        await say(kind, **options)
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
    async def reply(_text):
        runtime.say("Thank you. ")
        assert await runtime.went_ahead()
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


def quiet_line(runtime, seconds=1.0):
    for _ in range(round(seconds * 50)):
        runtime.push(bytes(320))


def test_the_assistant_goes_on_after_a_pause_cut_its_goodbye():
    asked = []

    def reply(text):
        asked.append(text)
        return SpokenReply("Goodbye." if text else "Is there anything else?", bool(text))

    runtime = ending_call("goodbye")
    runtime.reply = reply
    runtime._turn(array("h", [900] * 1600))
    runtime.pause()
    quiet_line(runtime, 3)
    runtime.resume()
    quiet_line(runtime, 0.9)
    assert asked == ["Hello."]
    quiet_line(runtime, 0.1)
    assert asked == ["Hello.", ""]
    assert runtime.poll()
    assert [turn["text"] for turn in runtime.turns] == [
        "Hello.",
        "Goodbye.",
        "Is there anything else?",
    ]
    runtime._echo_until = 0
    quiet_line(runtime, 3)
    assert len(asked) == 2  # once is enough


def test_a_phrase_nobody_heard_during_a_pause_is_made_up_for():
    asked = []
    runtime = make_runtime(reply=lambda text: asked.append(text) or "Sorry, once more?")
    runtime.pause()
    runtime.push(SPOKEN)
    runtime.resume()
    quiet_line(runtime)
    assert asked == [""]


def test_nothing_is_said_after_a_pause_that_cut_nothing():
    asked = []
    runtime = make_runtime(reply=lambda text: asked.append(text) or "hi")
    pause_and_resume(runtime)
    quiet_line(runtime, 3)
    assert asked == []


@pytest.mark.parametrize("line", ["hold", "ivr", "survey"])
def test_the_assistant_does_not_go_on_with_a_machine(line):
    runtime = ending_call("goodbye")
    runtime._turn(array("h", [900] * 1600))
    pause_and_resume(runtime)
    runtime.line = line
    quiet_line(runtime, 3)
    assert runtime.poll() == []


def test_the_other_side_speaks_first_after_a_pause():
    asked = []
    runtime = ending_call("goodbye")
    runtime.reply = lambda text: asked.append(text) or "Yes."
    runtime._turn(array("h", [900] * 1600))
    pause_and_resume(runtime)
    runtime.push(SPOKEN)
    runtime.poll()
    runtime._echo_until = 0
    quiet_line(runtime, 3)
    assert asked == ["Hello.", "Hello."]


def test_a_cut_greeting_is_said_again_as_it_is():
    said = []
    runtime = make_runtime(
        greeting="Hello, this is an AI assistant.",
        reply=lambda _: pytest.fail("the model is not needed"),
        synthesize=lambda text: said.append(text) or array("h", [1000] * 8000),
    )
    runtime.start(drain=False)
    pause_and_resume(runtime)
    quiet_line(runtime)
    assert said == ["Hello, this is an AI assistant."] * 2


def test_a_failure_while_going_on_is_not_repeated_forever():
    runtime = ending_call("goodbye")
    runtime._turn(array("h", [900] * 1600))
    pause_and_resume(runtime)
    asked = []

    def fail(text):
        asked.append(text)
        raise RuntimeError("service down")

    runtime.reply = fail
    quiet_line(runtime)
    assert runtime.poll()  # asks to repeat
    runtime._echo_until = 0
    quiet_line(runtime, 3)
    assert asked == [""]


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


GREETING = "Hello, this is an AI assistant."


def test_an_opening_that_was_heard_is_not_said_again():
    said, asked = [], []
    runtime = make_runtime(
        greeting=GREETING,
        reply=lambda text: asked.append(text) or "Could you repeat that?",
        synthesize=lambda text: said.append(text) or array("h", [1000] * 8000),
    )
    runtime.start()
    runtime.pause()
    runtime.push(SPOKEN)
    runtime.resume()
    quiet_line(runtime)
    assert asked == [""] and said == [GREETING, "Could you repeat that?"]


def test_a_pending_opening_does_not_keep_the_call_silent():
    asked = []
    runtime = make_runtime(greeting=GREETING, greet_on_answer=False)
    runtime.reply = lambda text: asked.append(text) or SpokenReply("" if text else GREETING)
    runtime.start(drain=False)
    runtime.push(SPOKEN)
    runtime.pause()
    runtime.push(SPOKEN)
    runtime.resume()
    quiet_line(runtime)
    assert asked == ["hello", ""] and runtime.poll()


@pytest.mark.parametrize("step_in", [CallRuntime.pause, pause_and_resume])
@pytest.mark.parametrize("failures", [1, MAX_FAILURES])
def test_a_pause_while_a_failure_phrase_is_prepared_does_not_silence_the_call(step_in, failures):
    runtime = ending_call("failures")
    for _ in range(failures - 1):
        runtime._turn(PHRASE)
        runtime.poll()
    runtime._phrase_cache.clear()
    sound = runtime.synthesize
    runtime.synthesize = lambda text: step_in(runtime) or sound(text)
    runtime._turn(PHRASE)
    heard = bool(runtime.poll())
    runtime.synthesize = sound
    runtime.resume()
    runtime.reply = lambda _: "Where were we?"
    quiet_line(runtime)
    assert not runtime.finished
    # The only case with nothing left to add: the request to repeat was heard.
    assert bool(runtime.poll()) == (not heard or failures == MAX_FAILURES)


def test_a_takeover_leaves_nothing_to_go_on_with():
    runtime = ending_call("goodbye")
    runtime.take_over()
    runtime.speak_operator(bytes(3200))
    runtime.pause()
    runtime.hand_back()
    runtime.resume()
    asked = []
    runtime.reply = lambda text: asked.append(text) or "Hello?"
    quiet_line(runtime, 3)
    assert asked == []


def test_a_takeover_while_the_assistant_holds_back_ends_its_plan():
    runtime = ending_call("goodbye")
    runtime._turn(PHRASE)
    pause_and_resume(runtime)
    asked = []

    def held(text):
        asked.append(text)
        runtime.take_over()
        return SpokenReply("", held_back=True)

    runtime.reply = held
    quiet_line(runtime)
    runtime.hand_back()
    quiet_line(runtime, 3)
    assert asked == [""]


def test_noise_while_going_on_does_not_silence_the_call():
    runtime = ending_call("goodbye")
    runtime._turn(PHRASE)
    pause_and_resume(runtime)
    replies = [SpokenReply("", held_back=True), SpokenReply("So, is tomorrow possible?")]
    runtime.reply = lambda _: replies.pop(0)
    quiet_line(runtime, 2)
    assert not replies and runtime.poll()


def test_a_failure_while_going_on_is_heard_before_the_line_is_known():
    runtime = ending_call("failures")
    runtime.line = ""
    runtime._cut_off = True
    quiet_line(runtime)
    assert runtime.poll()


def test_a_repeated_opening_waits_for_the_other_side():
    talk = array("h", [6000] * (FRAME_SAMPLES * 15)).tobytes()
    interrupts = [pause_and_resume, lambda runtime: None]
    runtime = make_runtime(greeting=GREETING)
    runtime.start(drain=False)
    interrupts.pop(0)(runtime)
    sound = runtime.synthesize
    runtime.synthesize = lambda text: runtime.hear(talk) and None or sound(text)
    quiet_line(runtime)
    assert runtime.poll() == []
    runtime.synthesize = sound
    runtime.push(talk[: FRAME_SAMPLES * 2])
    runtime._processed_ms = runtime._heard_ms  # it was only noise
    quiet_line(runtime, 3)
    assert runtime.poll()


def test_the_quiet_second_is_not_a_slow_reply():
    runtime = ending_call("goodbye")
    runtime._turn(PHRASE)
    pause_and_resume(runtime)
    records = []
    quiet_line(runtime)
    runtime.take_frame(session_id="call", report=records.append)
    assert records[0]["silence_ms"] == 0
