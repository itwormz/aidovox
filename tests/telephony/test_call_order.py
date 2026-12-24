"""Pauses, takeovers, hints and hang-ups in any order keep a call consistent.

Hypothesis invents the order and shortens a failing one. Things happen between turns,
while the reply is thought up, and between the pieces of its sound. The voice is
synthetic: every reply has its own loudness, so a played frame tells what it belongs to.
Everything runs in one thread; the greeting and replies spoken while the model is still
writing them are not covered here.
"""

from __future__ import annotations

from array import array
from collections import deque
from collections.abc import Callable, Iterator

from hypothesis import settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, initialize, invariant, precondition, rule
from support.scripted_call import CallRuntime, now

from aidovox.telephony.issues import COMPARED
from aidovox.telephony.runtime import (
    FRAME_MS,
    FRAME_SAMPLES,
    RESUME_QUIET_MS,
    SPEECH_BUFFER_FRAMES,
    SpokenReply,
)

REPLIES = (
    "Хочу записаться на завтра на десять утра.",
    "Подскажите, сколько стоит доставка в другой город?",
    "Мой заказ до сих пор не пришёл, проверьте его статус.",
)
HINT = "Уточни адрес"
WAIT = "Минутку."
WAIT_LEVEL = 30000
LEVEL = 100
PIECES = 3
PHRASE = array("h", [900] * 1600)

BLIP = "pause and resume"  # too quick for the voice to notice in between

NOTHING = [None] * 4
THINKING = st.lists(
    st.sampled_from(["wait", "pause", "resume", BLIP, "takeover", "hand back"]), max_size=2
)
# One event before each piece of the sound.
SPEAKING = st.tuples(
    *[st.sampled_from([*NOTHING, "play", "pause", "resume", BLIP, "takeover", "hand back", "stop"])]
    * PIECES
)


class CallOrder(RuleBasedStateMachine):
    @initialize(barge_in=st.booleans(), streamed=st.booleans())
    def answer_the_phone(self, barge_in: bool, streamed: bool) -> None:
        self.now = 0.0
        self.epoch = 0  # when the turn began
        self.number = 0  # of the reply synthesized last
        self.texts: dict[int, str] = {}
        self.heard: list[int] = []
        self.cut: set[int] = set()  # interrupted while they were synthesized
        self.records: list[dict] = []
        self.reply = SpokenReply("")
        self.thinking: list[str] = []
        self.speaking: tuple[str | None, ...] = ()
        self.expected: int | None = None  # a whole reply that has to be heard
        self.stopped = self.goodbye = self.synthesizing = False
        self.owed = False  # a pause cut words that nobody has replaced yet
        self.again: set[int] = set()  # said to make up for them
        self.runtime = CallRuntime(
            transcribe=lambda _: "Да.",
            reply=self.think,
            synthesize=self.synthesize,
            synthesize_stream=self.stream if streamed else None,
            phrases=lambda _: WAIT,
            barge_in=barge_in,
            clock=lambda: self.now,
        )

    def sound(self, level: int, frames: int) -> array:
        rate = self.runtime.tts_rate // self.runtime.sample_rate
        return array("h", [level] * (FRAME_SAMPLES * frames * rate))

    def think(self, _text: str) -> SpokenReply:
        for event in self.thinking:
            self.happen(event)
        return self.reply

    def begin(self, text: str) -> None:
        assert self.runtime._epoch == self.epoch, "a reply from before a takeover was spoken"
        self.number += 1
        self.texts[self.number] = text
        self.synthesizing = True
        self.happen(self.speaking[0])
        if self.runtime.paused:
            self.cut.add(self.number)  # paused earlier and still so with the first sound
        elif self.speaking[0] == BLIP:
            self.cut.discard(self.number)  # over before the first sound: nothing was cut

    def synthesize(self, text: str) -> array:
        if text == WAIT:
            return self.sound(WAIT_LEVEL, 2)
        self.begin(text)
        return self.sound(self.number * LEVEL, SPEECH_BUFFER_FRAMES)

    def stream(self, text: str) -> Iterator[array]:
        self.begin(text)
        for event in (*self.speaking[1:], None):
            yield self.sound(self.number * LEVEL, SPEECH_BUFFER_FRAMES)
            self.happen(event)

    def happen(self, event: str | None) -> None:
        if event in ("pause", BLIP) and (self.runtime._outgoing or self.goodbye):
            self.owed = True
        if event == "takeover":
            self.owed = False
        if event in ("pause", BLIP, "takeover") and not self.runtime.finished:
            self.goodbye = False  # the operator stepped in: no planned hang-up
        if event == "wait":
            now(self.runtime._say_phrase("wait"))
        elif event == "play":
            self.play(2)
        elif event == "pause":
            self.runtime.pause()
        elif event == "resume":
            self.runtime.resume()
        elif event == BLIP:
            self.runtime.pause()
            self.runtime.resume()
        elif event == "takeover":
            assert self.runtime.take_over()
        elif event == "hand back":
            now(self.runtime.hand_back())
        elif event == "stop":
            self.stopped = True
            self.runtime.stop()
        if event in ("pause", BLIP, "takeover", "stop"):
            self.expected = None
            if self.synthesizing:
                self.cut.add(self.number)

    def play(self, frames: int) -> None:
        for _ in range(frames):
            self.now += 0.02
            frame = self.runtime.take_frame(session_id="call", report=self.records.append)
            if frame is None:
                assert self.runtime.finished or not self.goodbye
                assert self.expected is None or self.expected in self.heard
                return
            level = max(array("h", frame))
            if level == WAIT_LEVEL:
                continue
            number = level // LEVEL
            assert number not in self.cut, "an interrupted reply went on"
            if number not in self.heard:
                self.heard.append(number)

    # What may happen between turns, in any order.

    # Without barge-in nobody is listened to while something plays.
    @precondition(lambda self: self.runtime.barge_in or not self.runtime._outgoing)
    @rule(
        text=st.sampled_from((*REPLIES, "", "")),
        goodbye=st.sampled_from([False] * 3 + [True]),
        thinking=THINKING,
        speaking=SPEAKING,
    )
    def the_other_side_speaks(
        self, text: str, goodbye: bool, thinking: list[str], speaking: tuple[str | None, ...]
    ) -> None:
        self.reply = SpokenReply(text, end_call=goodbye and bool(text))
        self.thinking, self.speaking = thinking, speaking
        self.now += 1
        if self.runtime.barge_in:
            self.expected = None  # the other side talked over the earlier reply
        taken = not self.runtime.paused
        if taken:
            self.owed = False  # they went on by themselves
        self.assistant_speaks(lambda: self.runtime._take_turn(PHRASE))
        if taken and not text:
            self.owed = False  # the assistant chose to say nothing

    @rule(
        goodbye=st.sampled_from([False] * 3 + [True]),
        thinking=THINKING,
        speaking=SPEAKING,
    )
    def the_line_is_quiet(
        self, goodbye: bool, thinking: list[str], speaking: tuple[str | None, ...]
    ) -> None:
        """Without a word from the other side only a cut reply is made up for."""
        call = self.runtime
        self.reply = SpokenReply(REPLIES[0], end_call=goodbye)
        self.thinking, self.speaking = thinking, speaking
        self.now += 1
        free = not (call.paused or call.takeover or call.finished or call._ending)
        due = free and self.owed and not call._outgoing
        before, self.owed = self.number, self.owed and not due
        silence = bytes(FRAME_SAMPLES * 2)
        self.assistant_speaks(
            lambda: [call._go_on_after_pause(silence) for _ in range(RESUME_QUIET_MS // FRAME_MS)]
        )
        if self.number > before:
            self.again.add(self.number)
        assert not due or self.number > before or call._epoch != self.epoch or call.finished

    def assistant_speaks(self, act: Callable[[], object]) -> None:
        before, self.epoch = self.number, self.runtime._epoch
        act()
        self.synthesizing = False
        if self.number != before and self.number not in self.cut:
            self.owed = False
        if self.number == before:
            return
        if self.number not in self.cut:
            self.expected = self.number
        if self.reply.end_call and self.number not in self.cut:
            self.goodbye = True
        if self.number in self.heard and self.number not in self.cut:
            self.play(1)  # its times are reported with the next frame

    @rule(frames=st.sampled_from([1, 2, 3, 100]))
    def the_line_plays(self, frames: int) -> None:
        self.play(frames)

    @rule(event=st.sampled_from(["pause", "resume", BLIP, "takeover", "hand back"]))
    def the_operator_acts(self, event: str) -> None:
        self.happen(event)

    @rule()
    def the_operator_hints(self) -> None:
        before = len(self.runtime.coach_notes)
        self.runtime.coach(HINT)
        assert self.runtime.coach_notes[before:] == [HINT]

    def teardown(self) -> None:
        """The call may end at any moment, and nothing follows it."""
        self.runtime.stop()
        before = self.number
        self.reply = SpokenReply(REPLIES[0])
        self.runtime._take_turn(PHRASE)
        assert self.number == before
        assert self.runtime.take_frame() is None

    # What must stay true.

    @invariant()
    def the_assistant_is_silent_when_told_to_be(self) -> None:
        if self.runtime.paused or self.runtime.takeover or self.runtime.finished:
            assert not self.runtime._outgoing

    @invariant()
    def only_a_goodbye_or_the_operator_ends_the_call(self) -> None:
        assert not self.runtime.finished or self.stopped or self.goodbye

    @invariant()
    def only_heard_replies_count_as_repeated(self) -> None:
        said: deque[str] = deque(maxlen=COMPARED)
        repeated = 0
        for number in self.heard:
            if number in self.again:
                continue  # said again after a pause, on purpose
            repeated += self.texts[number] in said
            said.append(self.texts[number])
        found = [issue for issue in self.runtime.issues.items if issue["kind"] == "repeated"]
        assert len(found) == repeated

    @invariant()
    def each_whole_reply_is_timed_once_if_heard(self) -> None:
        turns = [record["turn"] for record in self.records]
        assert len(turns) == len(set(turns)) == len([n for n in self.heard if n not in self.cut])
        assert all(record["segment_to_first_pcm_ms"] >= 0 for record in self.records)


CallOrder.TestCase.settings = settings(
    max_examples=2500, stateful_step_count=30, deadline=None, derandomize=True
)
TestCallOrder = CallOrder.TestCase
