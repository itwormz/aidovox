"""Any order of pauses, takeovers, hints and hang-ups keeps a call consistent.

Hypothesis invents the order and shortens a failing one. The voice is synthetic: every
reply is a sound of its own level, so each played frame tells which reply it belongs to.
"""

from __future__ import annotations

from array import array
from collections import deque

from hypothesis import settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, initialize, invariant, precondition, rule

from aidovox.telephony.issues import COMPARED
from aidovox.telephony.runtime import FRAME_SAMPLES, CallRuntime

REPLIES = (
    "Хочу записаться на завтра на десять утра.",
    "Подскажите, сколько стоит доставка в другой город?",
    "Мой заказ до сих пор не пришёл, проверьте его статус.",
)
PHRASE = array("h", [900] * 1600)
WAIT = b"\x01\x00" * FRAME_SAMPLES
REPLY_FRAMES = 3


class CallOrder(RuleBasedStateMachine):
    @initialize(barge_in=st.booleans())
    def answer_the_phone(self, barge_in: bool) -> None:
        self.now = 0.0
        self.number = 0  # replies synthesized so far; also the level of their sound
        self.text = ""
        self.during = None
        self.texts: dict[int, str] = {}
        self.heard: list[int] = []
        self.records: list[dict] = []
        self.runtime = CallRuntime(
            transcribe=lambda _: "Да.",
            reply=lambda _: self.text,
            synthesize=self.synthesize,
            barge_in=barge_in,
            clock=lambda: self.now,
        )

    def synthesize(self, text: str) -> array:
        self.number += 1
        self.texts[self.number] = text
        if self.during is not None:
            self.during()
        samples = FRAME_SAMPLES * REPLY_FRAMES * self.runtime.tts_rate
        return array("h", [self.number * 100] * (samples // self.runtime.sample_rate))

    def take(self) -> bytes | None:
        self.now += 0.02
        frame = self.runtime.take_frame(session_id="call", report=self.records.append)
        if frame is not None and frame != WAIT:
            level = round(max(array("h", frame)) / 100)
            if level not in self.heard:
                self.heard.append(level)
        return frame

    # What may happen in a call, in any order.

    # Without barge-in nobody is listened to while a reply plays.
    @precondition(lambda self: self.runtime.barge_in or set(self.runtime._outgoing) <= {WAIT})
    @rule(
        text=st.sampled_from((*REPLIES, "")),
        during=st.sampled_from([None, None, None, "pause", "takeover"]),
    )
    def the_other_side_speaks(self, text: str, during: str | None) -> None:
        actions = {
            "pause": self.runtime.pause,
            "takeover": lambda: self.runtime.set_takeover(True),
        }
        self.text, self.during = text, actions.get(during or "")
        self.now += 1
        self.runtime._take_turn(PHRASE)
        self.during = None

    @rule(count=st.integers(1, 5))
    def the_line_plays(self, count: int) -> None:
        for _ in range(count):
            self.take()

    @precondition(lambda self: not self.silent and not self.runtime._outgoing)
    @rule()
    def a_wait_phrase_plays(self) -> None:
        self.runtime._outgoing.extend([WAIT] * 2)

    @precondition(lambda self: not self.runtime.paused)
    @rule()
    def the_operator_pauses(self) -> None:
        self.runtime.pause()

    @precondition(lambda self: self.runtime.paused)
    @rule()
    def the_operator_resumes(self) -> None:
        self.runtime.resume()
        assert self.take() is None

    @precondition(lambda self: not self.runtime.takeover)
    @rule()
    def the_operator_takes_over(self) -> None:
        assert self.runtime.set_takeover(True)

    @precondition(lambda self: self.runtime.takeover)
    @rule()
    def the_operator_hands_back(self) -> None:
        assert self.runtime.set_takeover(False)
        assert self.take() is None

    @rule()
    def the_operator_hints(self) -> None:
        self.runtime.coach("Уточни адрес")

    def teardown(self) -> None:
        """The call may end at any moment, and nothing follows it."""
        self.runtime.stop()
        assert self.take() is None
        self.text = REPLIES[0]
        self.runtime._take_turn(PHRASE)
        assert self.take() is None

    # What must stay true.

    @property
    def silent(self) -> bool:
        return self.runtime.paused or self.runtime.takeover

    @invariant()
    def the_assistant_is_silent_when_told_to_be(self) -> None:
        if self.silent:
            assert self.take() is None

    @invariant()
    def only_heard_replies_count_as_repeated(self) -> None:
        said: deque[str] = deque(maxlen=COMPARED)
        repeated = 0
        for number in self.heard:
            repeated += self.texts[number] in said
            said.append(self.texts[number])
        found = [issue for issue in self.runtime.issues.items if issue["kind"] == "repeated"]
        assert len(found) == repeated

    @invariant()
    def each_reply_is_timed_once_and_only_if_heard(self) -> None:
        turns = [record["turn"] for record in self.records]
        assert len(turns) == len(set(turns)) == len(self.heard)
        assert all(record["segment_to_first_pcm_ms"] >= 0 for record in self.records)


CallOrder.TestCase.settings = settings(
    max_examples=1000, stateful_step_count=30, deadline=None, derandomize=True
)
TestCallOrder = CallOrder.TestCase
