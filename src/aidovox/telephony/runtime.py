"""Real-time call runtime: Asterisk AudioSocket <-> STT/LLM/TTS.

The runtime is split into testable, dependency-injected pieces:

- ``SpeechSegmenter`` turns a stream of 8 kHz PCM into utterances using a simple
  energy VAD (no external model needed).
- ``CallRuntime`` handles turn-taking: transcribe an utterance, ask the dialogue
  for a reply, synthesize it and queue 8 kHz frames for playback. A reply may also
  press keypad keys for phone menus. Speaking can be interrupted (barge-in) and
  the call is bounded by ``max_seconds``.
- ``AudioSocketServer`` is the asyncio TCP server that speaks the AudioSocket
  protocol to Asterisk and drives one ``CallRuntime`` per connection.

No network, model or telephony is touched here; callers inject the STT/LLM/TTS
callables so the loop is fully unit-testable.
"""

from __future__ import annotations

import asyncio
import json
import logging
import math
import queue
import re
import threading
import time
from array import array
from collections import deque
from collections.abc import Awaitable, Callable, Iterable, Iterator, Mapping, Sequence
from concurrent.futures import Future
from concurrent.futures import TimeoutError as FutureTimeout
from contextlib import suppress
from dataclasses import dataclass, field

from ..voice.contracts import describe_failure
from .ami import DtmfError
from .audiosocket import (
    FRAME_SAMPLES,
    SAMPLE_RATE,
    TYPE_PCM_8K,
    TYPE_TERMINATE,
    TYPE_UUID,
    FrameBuffer,
    MediaSession,
    encode_frame,
    pcm_frames,
    resample_pcm16,
)
from .issues import IssueLog

logger = logging.getLogger(__name__)

FRAME_MS = 20
MODEL_RATE = 16_000
DEFAULT_TTS_RATE = 24_000
SPEECH_RMS = 400.0
SILENCE_FRAME = b"\x00" * (FRAME_SAMPLES * 2)
DTMF_KEYS = re.compile(r"[0-9*#]{1,32}")
# About five seconds of tagged frames per listener before frames are dropped.
LISTEN_BACKLOG = 500
# At most one second of operator audio waits for playback.
OPERATOR_BACKLOG = 50
# How long hand-back waits for the operator's last phrase to be transcribed.
OPERATOR_NOTE_SECONDS = 15
# How long a keypad press may take: a base plus some time per digit.
KEYPAD_SECONDS = 10
KEYPAD_DIGIT_SECONDS = 1
# The final report must not keep the line busy for long.
REPORT_SECONDS = 15
# Silence after the operator resumes the assistant before it goes on by itself.
RESUME_QUIET_MS = 1000
# Speech in progress is transcribed again after this much new audio.
PARTIAL_STEP_MS = 1200
# New speech this long, heard while a reply is prepared, means they had only paused.
RESUMED_SPEECH_MS = 200
# Answer anyway after this many replies in a row were held back.
MAX_HELD_REPLIES = 5
# Recognition starts at this silence; the phrase ends later, so its text is ready sooner.
# Not below the segmenter's padding: the audio must be the same as at the end.
EARLY_SILENCE_MS = 240
# Say "one moment" when a reply takes longer than this.
WAIT_NOTICE_SECONDS = 4.0
# End the call after this many failed turns in a row.
MAX_FAILURES = 3


def _rms(samples: array) -> float:
    if not samples:
        return 0.0
    return math.sqrt(sum(sample * sample for sample in samples) / len(samples))


# Speech buffered before playback starts, against gaps in the synthesis stream.
SPEECH_BUFFER_FRAMES = 15
# Hold music: speech has quiet gaps between syllables and words, music hardly any.
MUSIC_MIN_MS = 5000  # shorter sounds may be "Hello, workshop, George speaking"
MUSIC_QUIET_SHARE = 0.12
# A music-like sound on hold is still transcribed this often, to catch announcements.
MUSIC_CHECK_SECONDS = 60.0


def quiet_share(samples: array, frame: int, speech_rms: float) -> float:
    """Share of 20 ms frames far below the sound's median level, trailing silence aside."""
    levels = [_rms(samples[i : i + frame]) for i in range(0, len(samples) - frame + 1, frame)]
    while levels and levels[-1] < speech_rms:
        levels.pop()
    if not levels:
        return 1.0
    median = sorted(levels)[len(levels) // 2]
    return sum(level < median / 4 for level in levels) / len(levels)


def pcm16_to_wav(samples: array, rate: int) -> bytes:
    """Wrap raw 16-bit mono PCM in a minimal WAV container for STT upload."""
    import wave
    from io import BytesIO

    buffer = BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(samples.tobytes())
    return buffer.getvalue()


class SpeechSegmenter:
    """Energy-based utterance segmentation for one 8 kHz stream."""

    def __init__(
        self,
        rate: int = SAMPLE_RATE,
        speech_rms: float = SPEECH_RMS,
        silence_ms: int = 600,
        min_speech_ms: int = 250,
        max_speech_ms: int = 15_000,
        padding_ms: int = 200,
    ):
        self.frame = max(1, int(rate * FRAME_MS / 1000))
        self.speech_rms = speech_rms
        self.silence_frames = max(1, silence_ms // FRAME_MS)
        self.min_frames = max(1, min_speech_ms // FRAME_MS)
        self.max_samples = max(self.frame, int(rate * max_speech_ms / 1000))
        self.padding_frames = max(0, padding_ms // FRAME_MS)
        self._pending = array("h")
        self._buffer = array("h")
        self.ended_silence_ms = 0  # silence that ended the latest phrase
        self._silence = 0
        self._active = False

    def feed(self, samples: array) -> list[array]:
        self._pending.extend(samples)
        utterances: list[array] = []
        while len(self._pending) >= self.frame:
            chunk = self._pending[: self.frame]
            del self._pending[: self.frame]
            utterance = self._consume(chunk)
            if utterance is not None:
                utterances.append(utterance)
        return utterances

    @property
    def silence_ms(self) -> int:
        """Silence after the words collected so far."""
        return self._silence * FRAME_MS

    @property
    def active(self) -> bool:
        """True while an utterance is being collected."""
        return self._active

    def snapshot(self) -> array:
        """A copy of the utterance collected so far."""
        return array("h", self._buffer) if self._active else array("h")

    def flush(self) -> array | None:
        if not self._active:
            return None
        return self._close()

    def _consume(self, chunk: array) -> array | None:
        voiced = _rms(chunk) >= self.speech_rms
        if not self._active:
            if voiced:
                self._active = True
                self._silence = 0
                self._buffer = array("h", chunk)
            return None
        if voiced:
            self._silence = 0
            self._buffer.extend(chunk)
        else:
            self._silence += 1
            if self._silence <= self.padding_frames:
                self._buffer.extend(chunk)
        if self._silence >= self.silence_frames or len(self._buffer) >= self.max_samples:
            return self._close()
        return None

    def _close(self) -> array | None:
        utterance = self._buffer
        self.ended_silence_ms = self.silence_ms
        self._buffer = array("h")
        self._active = False
        self._silence = 0
        if len(utterance) < self.min_frames * self.frame:
            return None
        return utterance


@dataclass
class KeypadJob:
    """Keypad tones on their way: ``sent`` digits are confirmed, one may be in flight.

    The sender (event loop) and the waiting turn (worker thread) share it; every change
    and the final snapshot go through ``_lock``.
    """

    keys: str
    future: Future | None = None
    sent: int = 0
    in_flight: bool = False
    cancelled: bool = False  # checked before each digit: stop the rest of the sequence
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False, compare=False)

    @classmethod
    def schedule(cls, keys: str, send, loop: asyncio.AbstractEventLoop) -> KeypadJob:
        """Run ``send(job)`` on ``loop`` from another thread."""
        job = cls(keys)
        job.future = asyncio.run_coroutine_threadsafe(send(job), loop)
        return job

    def wait(self, timeout: float) -> None:
        """Wait for the sequence; on a timeout cancel the rest and raise ``FutureTimeout``."""
        if self.future is None:
            return
        try:
            self.future.result(timeout=timeout)
        except FutureTimeout:
            self.future.cancel()
            raise

    def begin(self) -> bool:
        """Start the next digit unless the sequence was stopped."""
        with self._lock:
            if self.cancelled:
                return False
            self.in_flight = True
            return True

    def played(self) -> None:
        with self._lock:
            self.in_flight = False
            self.sent += 1

    def failed(self, uncertain: bool) -> None:
        """The digit was rejected (not played) or its fate is unknown."""
        with self._lock:
            self.in_flight = uncertain

    def stop(self) -> tuple[int, bool]:
        """Stop the rest; the confirmed count and whether a digit may still have played."""
        with self._lock:
            self.cancelled = True
            return self.sent, self.in_flight


@dataclass(frozen=True)
class KeypadResult:
    sent: str  # digits confirmed as played
    uncertain: str = ""  # a digit whose fate is unknown after a timeout or a lost link

    def describe(self, keys: str) -> str:
        text = f"Only {self.sent or 'none'} of the keypad tones {keys} went through"
        if self.uncertain:
            text += f"; {self.uncertain} may or may not have been played"
        return text


@dataclass(frozen=True)
class SpokenReply:
    text: str
    end_call: bool = False
    dtmf: str = ""
    # What the other side is: "person", "ivr" or "hold"; empty when unknown.
    line: str = ""
    # A remark for the operator only; never spoken.
    note: str = ""
    # How the call ended up (one of ``OUTCOMES``) and what was learned.
    outcome: str = ""
    result: Mapping[str, object] | None = None
    # Asks the operator to step in (one of ``ALERTS``).
    alert: str = ""
    # The other side went on talking: say nothing and answer the whole phrase later.
    held_back: bool = False


@dataclass
class ReplySpeech:
    """A reply that is spoken part by part while the model is still writing it."""

    epoch: int
    asked: float  # when the model got the request
    pauses: int  # the operator's pauses before this reply
    metrics: dict = field(default_factory=dict)
    text: str = ""
    end_call: bool = False
    parts: queue.Queue[str | None] = field(default_factory=queue.Queue)
    thread: threading.Thread | None = None
    error: Exception | None = None
    audible: bool = False  # its first sound is on the way to the other side
    dropped: bool = False  # they went on talking before that sound
    sounded: bool = False  # its first frame was handed off for playback
    when_heard: Callable[[], None] | None = None
    settled: threading.Event = field(default_factory=threading.Event)

    def begin(self, continuing: bool) -> bool:
        """Called with the first sound ready; False drops the reply."""
        self.audible, self.dropped = not continuing, continuing
        self.settled.set()
        return self.audible

    def note_sound(self) -> None:
        self.sounded = True
        if self.when_heard is not None:
            self.when_heard()

    def tell_when_heard(self, tell: Callable[[], None]) -> None:
        """Call ``tell`` once any of the reply plays: now, with its first frame, or never."""
        if self.sounded:
            tell()
        else:
            self.when_heard = tell

    def went_ahead(self) -> bool:
        """Wait for the first sound; False if the reply was dropped instead."""
        self.settled.wait()
        return not self.dropped

    def add(
        self,
        text: str,
        speak: Callable[..., None],
        clock: Callable[[], float],
        continuing: Callable[[], bool],
    ) -> None:
        """Speak ``text`` after the earlier parts; the first part starts the playback."""
        if self.thread is None:
            self.metrics["llm_ms"] = round((clock() - self.asked) * 1000)
            self._start(speak, continuing)
        self.text += text
        self.parts.put(text)

    def _start(self, speak: Callable[..., None], continuing: Callable[[], bool]) -> None:
        def run() -> None:
            try:
                speak(
                    self._written(),
                    metrics=self.metrics,
                    epoch=self.epoch,
                    end_call=lambda: self.end_call,
                    begin=lambda: self.begin(continuing()),
                    on_sound=self.note_sound,
                )
            except Exception as error:  # noqa: BLE001 - raised again in the turn's thread
                self.error = error
            finally:
                self.settled.set()

        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()

    def _written(self) -> Iterator[str]:
        for part in iter(self.parts.get, None):
            yield part
            # Synthesized. Without any sound there is nothing to wait for either.
            self.settled.set()

    def close(self) -> None:
        """No more parts; wait until everything is synthesized."""
        if self.thread is not None:
            self.parts.put(None)
            self.thread.join()

    def finish(self, answer: str, end_call: bool) -> None:
        """Speak what is left of the whole ``answer``."""
        if answer.startswith(self.text) and answer != self.text:
            self.parts.put(answer[len(self.text) :])
        self.end_call = end_call
        self.close()
        if self.error is not None:
            raise self.error


LINE_KINDS = {"person", "ivr", "hold", "survey"}
# Reported by the assistant; the runtime adds its own when the call ends without one.
OUTCOMES = {
    "resolved",
    "partially_resolved",
    "not_resolved",
    "callback_promised",
    "channel_required",
    "holder_required",
    "ai_refused",
    "voicemail",
    "closed",
    "ivr_failed",
    "wrong_number",
}
# Moments when the person behind the call should step in or answer.
ALERTS = {
    "code",  # a one-time code, password or PIN is requested
    "holder",  # they want the account holder
    "ai_refused",  # they will not talk to an automated assistant
    "question",  # a question only the person can answer
}
# end_reason -> outcome when the assistant reported none.
RUNTIME_OUTCOMES = {
    "hold_limit": "hold_limit",
    "time_limit": "time_limit",
    "operator": "stopped",
    "assistant": "ended",
    "service_failure": "service_failure",
}


class Recording:
    """Capture separate 8 kHz tracks, including silence, bounded by the call limit."""

    def __init__(self, seconds: float):
        self.limit = int(seconds * SAMPLE_RATE) * 2
        self.incoming = bytearray()
        self.outgoing = bytearray()

    def append(self, track: bytearray, frame: bytes) -> None:
        track.extend(frame[: self.limit - len(track)])

    def wav(self) -> bytes:
        import io
        import wave

        length = max(len(self.incoming), len(self.outgoing)) // 2
        stereo = array("h", [0]) * (length * 2)
        for i, track in enumerate((self.incoming, self.outgoing)):
            samples = len(track) // 2
            stereo[i : i + 2 * samples : 2] = array("h", track[: samples * 2])
        out = io.BytesIO()
        with wave.open(out, "wb") as stream:
            stream.setparams((2, 2, SAMPLE_RATE, 0, "NONE", ""))
            stream.writeframes(stereo.tobytes())
        return out.getvalue()


class CallRuntime:
    """Turn-taking loop for one call. All heavy work is injected."""

    def __init__(
        self,
        transcribe: Callable[[array], str],
        reply: Callable[[str], str | SpokenReply],
        synthesize: Callable[[str], array],
        *,
        synthesize_stream: Callable[[str], object] | None = None,
        greeting: str | None = None,
        sample_rate: int = SAMPLE_RATE,
        tts_rate: int = DEFAULT_TTS_RATE,
        max_seconds: float = 1800.0,
        clock: Callable[[], float] = time.monotonic,
        on_turn: Callable[[dict[str, str]], None] | None = None,
        barge_in: bool = False,
        language: str = "",
        languages: Sequence[str] = (),
        prompt: Callable[[str], str] | None = None,
        description: dict | None = None,
        metric_context: dict | None = None,
        recording: Recording | None = None,
        on_finish: Callable[[list[dict[str, str]], dict], None] | None = None,
        translate: Callable[[str, str], str] | None = None,
        greet_on_answer: bool = True,
        greeting_wait: float = 2.0,
        max_hold_seconds: float = 0,
        hold_alert_seconds: float = 0,
        remember: Callable[[str, str], None] | None = None,
        report: Callable[[], tuple[str, dict[str, object]]] | None = None,
        judge: Callable[[str], tuple[str, list[dict[str, object]]]] | None = None,
        phrases: Callable[[str], str] | None = None,
        early_transcription: bool = False,
    ):
        self.transcribe = transcribe
        self.reply = reply
        self.synthesize = synthesize
        self.synthesize_stream = synthesize_stream
        self.barge_in = barge_in
        self.greeting = greeting
        self.sample_rate = sample_rate
        self.tts_rate = tts_rate
        self.max_seconds = max_seconds
        self.clock = clock
        self.on_turn = on_turn
        self.segmenter = SpeechSegmenter(rate=sample_rate)
        self.turns: list[dict[str, str]] = []
        self.on_finish = on_finish
        self.finished = False
        self._ending = False
        self.paused = False
        self.recording = recording
        self.language = language
        self.languages = list(languages)
        self.description = description or {}
        self.last_request: dict = {}
        self._prompt = prompt
        self.coach_notes: list[str] = []
        self._outgoing: deque[bytes] = deque()
        self._started: float | None = None
        self._ended: float | None = None
        self._echo_until = 0.0
        self._lock = threading.Lock()
        self._hand_back_lock = threading.Lock()  # one hand-back at a time
        self._pending_metrics: dict | None = None
        self._pause_count = 0
        # A pause cut the assistant off or hid a phrase: go on by itself after ``resume``.
        self._cut_off = False
        self._opening_cut = False  # those words were the opening line
        self._resumed_quiet_ms = 0.0
        self.metric_context = metric_context or {}
        self._turn_index = 0
        self._stage = "listening"
        # Set by the AudioSocket server when the PBX can send keypad tones.
        # Sends keypad tones; may return a future that completes once they are played.
        self.send_dtmf: Callable[[str], object] | None = None
        # Operator-only translation; turn index -> {"language", "text"}, -1 is the greeting.
        self.translate = translate
        self.translate_to = ""
        self.translations: dict[int, dict[str, str]] = {}
        self._translation_jobs: queue.Queue[int | None] | None = None
        # Outbound calls may reach a menu or a hold queue: listen before the opening line.
        self.greet_on_answer = greet_on_answer
        self.greeting_wait = greeting_wait
        self.greeting_pending = False
        self.last_utterance_ms = 0
        # Speech that arrived and speech already processed; the rest came meanwhile.
        self._heard_ms = self._processed_ms = 0.0
        self._unfinished: dict | None = None  # a phrase whose reply was held back
        self._held_replies = 0
        self._quiet_ms = 0.0
        self._speech: ReplySpeech | None = None  # the reply being prepared
        self.early_transcription = early_transcription
        self._early: tuple[array, Future] | None = None  # audio and its coming text
        # Stock phrases by kind ("wait", "repeat", "failure") in the language of the call.
        self.phrases = phrases
        self._phrase_cache: dict[str, array] = {}
        self._failures = 0  # failed turns in a row
        self.line = ""
        self.hold_since: float | None = None
        # Music-like sounds on hold skipped before speech recognition.
        self.music_skipped = 0
        self._music_checked = -math.inf
        self.max_hold_seconds = max_hold_seconds
        self.hold_alert_seconds = hold_alert_seconds
        self.end_reason = ""
        self.outcome = ""
        self.result: dict[str, object] = {}
        # Operator alerts in order; ``alert`` is the latest with its note and call time.
        self.alerts: list[str] = []
        self._pauses: list[int] = []  # ms before each reply, as the other side hears it
        self.issues = IssueLog()
        self.alert: dict[str, object] | None = None
        # Live supervision: listeners get tagged 20 ms frames, 0 = other side, 1 = our side.
        self.listeners: set[asyncio.Queue[bytes | None]] = set()
        # While the operator speaks, the assistant only transcribes; ``remember`` keeps
        # those lines in the dialogue so the assistant can continue afterwards.
        self.takeover = False
        self.remember = remember
        self._report = report
        # Checks the success criteria once the call is over and settles the outcome.
        self._judge = judge
        self.criteria: list[dict[str, object]] = []
        self.judge_failed = False
        self._operator_segmenter = SpeechSegmenter(rate=sample_rate)
        self._operator_carry = b""
        self._operator_notes: list[threading.Thread] = []
        self._keypad_job: KeypadJob | None = None
        # The live connection whose microphone speaks during a takeover (set by the web layer).
        self.mic_owner: object | None = None
        # Bumped when the operator takes over: a reply begun earlier is dropped, not spoken.
        self._epoch = 0
        # Optional text while the other side is still speaking (extra STT requests).
        self.live_text = False
        self.partial = ""
        self._partial_ms = 0
        self._partial_busy = False
        self._utterance = 0

    def start(self, *, drain: bool = True) -> list[bytes]:
        self._started = self.clock()
        epoch = self._epoch
        if self.greeting and not self.greet_on_answer:
            self.greeting_pending = True
        elif self.greeting:
            self._stage = "tts"
            try:
                self._speak(self.greeting, epoch=epoch)
            finally:
                self._stage = "listening"
        return self.poll() if drain else []

    def pause(self) -> None:
        """Stop playback and ignore caller turns until ``resume``."""
        self.paused = True
        with self._lock:
            self._pause_count += 1
            # During a takeover what plays is the operator's own voice.
            if not self.takeover and (self._outgoing or self._ending or self._speech is not None):
                self._cut_off = True
                if self._outgoing and (not self.turns or self.turns[-1]["text"] == self.greeting):
                    self._opening_cut = True
            self._outgoing.clear()
            self._pending_metrics = None
            self._cancel_hang_up()

    def resume(self) -> None:
        self._resumed_quiet_ms = 0.0
        self.paused = False

    def _cancel_hang_up(self) -> None:
        """The operator stepped in: no hang-up after the last words (hold the lock)."""
        if self._ending and not self.finished:
            self._ending, self.end_reason = False, ""
            self._failures = 0  # the call goes on: count failures anew

    def stop(self, reason: str = "operator") -> None:
        """End the call; the server closes the socket so Asterisk hangs up."""
        self.end_reason = self.end_reason or reason
        self.finished = True
        with self._lock:
            self._outgoing.clear()
            self._pending_metrics = None
        self.close()

    def close(self) -> None:
        """Release the translation worker once the call is over."""
        if self._translation_jobs is not None:
            self._translation_jobs.put(None)
            self._translation_jobs = None

    def set_translation(self, language: str) -> bool:
        """Translate every line for the operator into ``language``; empty turns it off."""
        if language and self.translate is None:
            return False
        self.translate_to = language
        if not language or self.finished:
            return True
        if self._translation_jobs is None:
            self._translation_jobs = queue.Queue()
            threading.Thread(
                target=self._translate_lines, args=(self._translation_jobs,), daemon=True
            ).start()
        first = -1 if self.greet_on_answer and self.greeting else 0
        for index in range(first, len(self.turns)):
            self._translation_jobs.put(index)
        return True

    def transcript(self) -> list[dict]:
        """Turns with the operator's translation, if any."""
        translations = dict(self.translations)
        return [
            {**turn, "translation": translations[index]} if index in translations else dict(turn)
            for index, turn in enumerate(list(self.turns))
        ]

    def _queue_translation(self, index: int) -> None:
        if self.translate_to and self._translation_jobs is not None:
            self._translation_jobs.put(index)

    def _translate_lines(self, jobs: queue.Queue[int | None]) -> None:
        while (index := jobs.get()) is not None:
            language = self.translate_to
            done = self.translations.get(index)
            text = self.greeting if index < 0 else self.turns[index]["text"]
            if not language or not text or (done and done["language"] == language):
                continue
            try:
                translated = (self.translate(text, language) or "").strip()
            except Exception as error:  # a failed translation must never affect the call
                logger.warning("Could not translate a call line: %s", type(error).__name__)
                continue
            if translated:
                self.translations[index] = {"language": language, "text": translated}

    @property
    def next_turn(self) -> int:
        return self._turn_index + 1

    def note_issue(self, kind: str) -> None:
        """Record a problem that concerns the reply being prepared."""
        self.issues.add(kind, self.next_turn)

    def view_prompt(self) -> str:
        return self._prompt(self.language) if self._prompt else ""

    def switch_language(self, language: str) -> bool:
        if language not in self.languages:
            return False
        self.language = language
        return True

    def greet(self) -> None:
        """Speak the pending opening line as its own agent turn."""
        epoch = self._epoch  # a takeover from now on ends the greeting for good
        if not self.greeting_pending or not self.greeting:
            return
        self.greeting_pending = False
        self.turns.append({"role": "agent", "text": self.greeting, "turn": self._turn_index})
        self._queue_translation(len(self.turns) - 1)
        if self.on_turn is not None:
            self.on_turn(self.turns[-1])
        self._stage = "tts"
        try:
            self._speak(self.greeting, epoch=epoch)
        finally:
            self._stage = "listening"

    def listen(self) -> asyncio.Queue[bytes | None]:
        """Subscribe to the call audio; a slow listener loses frames, never the call."""
        listener: asyncio.Queue[bytes | None] = asyncio.Queue(maxsize=LISTEN_BACKLOG)
        self.listeners.add(listener)
        return listener

    def unlisten(self, listener: asyncio.Queue[bytes | None]) -> None:
        self.listeners.discard(listener)

    def broadcast(self, side: int, frame: bytes) -> None:
        for listener in list(self.listeners):
            with suppress(asyncio.QueueFull):
                listener.put_nowait(bytes([side]) + frame)

    def end_listeners(self) -> None:
        for listener in list(self.listeners):
            while listener.full():
                listener.get_nowait()
            listener.put_nowait(None)
        self.listeners.clear()

    def owned_takeover(self, connection: object) -> int | None:
        """The takeover ``connection`` holds, as a token for ``set_takeover(False, epoch=)``."""
        with self._lock:
            return self._epoch if self.takeover and self.mic_owner is connection else None

    def disconnect(self, connection: object) -> int | None:
        """A live connection closed; the takeover it held and must hand back, if any."""
        with self._lock:
            owner = self.mic_owner
            if owner is connection:
                self.mic_owner = None
            if self.takeover and (owner is connection or (owner is None and not self.listeners)):
                return self._epoch
            return None

    def set_takeover(
        self, active: bool, *, owner: object | None = None, epoch: int | None = None
    ) -> bool:
        """Hand the call to the operator's microphone, or back to the assistant.

        ``owner`` is the live connection taking over: it becomes the only one heard and
        its close hands the call back. A takeover held by another connection is never
        taken; returns whether the call is now in the requested state. ``epoch`` (from
        ``owned_takeover`` or ``disconnect``) limits a hand-back to that takeover, so a
        late one never ends the next. Starting never blocks; handing back may wait for
        speech recognition, so call it off the loop.
        """
        if active:
            with self._lock:
                if self.takeover:
                    return owner is None or self.mic_owner is owner
                self.mic_owner = owner
                self.greeting_pending = False
                self._operator_segmenter = SpeechSegmenter(rate=self.sample_rate)
                self._operator_carry = b""
                self._epoch += 1
                self.takeover = True
                self._cut_off = self._opening_cut = False  # the operator goes on instead
                self.issues.add("takeover", self._turn_index)
                self._outgoing.clear()
                self._pending_metrics = None
                # The assistant's plans end here: no hang-up after its goodbye, no more keys.
                self._cancel_hang_up()
                if self._keypad_job is not None:
                    self._keypad_job.stop()
            return True
        with self._lock:
            if not self.takeover:
                return True
            if epoch is None:
                epoch = self._epoch  # the takeover this hand-back ends
        with self._hand_back_lock:
            # A hand-back that waited here must not end a takeover started after it.
            with self._lock:
                if not self.takeover or self._epoch != epoch:
                    return True
            # The operator's last phrase belongs to the dialogue before the assistant resumes.
            for thread in self._operator_notes:
                thread.join(OPERATOR_NOTE_SECONDS)
            self._operator_notes.clear()
            rest = self._operator_segmenter.flush()
            if rest is not None:
                self._note_operator(rest)
            with self._lock:
                self.takeover = False
                self.mic_owner = None
                self._outgoing.clear()
                self._pending_metrics = None
        if any(turn["role"] == "operator" for turn in self.turns):
            self.coach("The operator spoke with the other side directly; continue from there.")
        return True

    def speak_operator(self, pcm_8k: bytes) -> None:
        """Queue operator microphone audio (8 kHz PCM16) for the other side."""
        if not self.takeover or self.finished:
            return
        data = self._operator_carry + pcm_8k
        cut = len(data) - len(data) % (FRAME_SAMPLES * 2)
        self._operator_carry = data[cut:]
        frames = [data[i : i + FRAME_SAMPLES * 2] for i in range(0, cut, FRAME_SAMPLES * 2)]
        with self._lock:
            self._outgoing.extend(frames)
            while len(self._outgoing) > OPERATOR_BACKLOG:
                self._outgoing.popleft()  # keep the operator's delay short
        samples = array("h")
        samples.frombytes(data[:cut])
        for utterance in self._operator_segmenter.feed(samples):
            thread = threading.Thread(target=self._note_operator, args=(utterance,), daemon=True)
            self._operator_notes = [note for note in self._operator_notes if note.is_alive()]
            self._operator_notes.append(thread)
            thread.start()

    def _note_operator(self, utterance: array) -> None:
        try:
            text = (self.transcribe(utterance) or "").strip()
        except Exception as error:
            logger.warning("Could not transcribe the operator: %s", type(error).__name__)
            return
        if text:
            self._hidden_turn("operator", text)

    def _hidden_turn(self, role: str, text: str) -> None:
        """A line the assistant did not answer; it still belongs to the dialogue."""
        self._remember_unfinished()
        self.turns.append({"role": role, "text": text, "turn": self._turn_index})
        self._queue_translation(len(self.turns) - 1)
        if self.remember is not None:
            self.remember(role, text)

    def _remember_unfinished(self) -> None:
        """Return a phrase that will get no reply to the dialogue."""
        unfinished, self._unfinished = self._unfinished, None
        if unfinished is not None and self.remember is not None:
            self.remember("user", unfinished["text"])

    def _live_partial(self) -> None:
        """Transcribe the utterance in progress for the operator, one request at a time."""
        if not self.live_text or self._partial_busy or not self.segmenter.active:
            return
        audio = self.segmenter.snapshot()
        duration = len(audio) * 1000 // self.sample_rate
        if duration - self._partial_ms < PARTIAL_STEP_MS:
            return
        self._partial_ms, self._partial_busy = duration, True
        utterance = self._utterance

        def run() -> None:
            try:
                text = (self.transcribe(audio) or "").strip()
            except Exception as error:
                logger.warning("Could not transcribe speech in progress: %s", type(error).__name__)
                text = ""
            finally:
                self._partial_busy = False
            if text and utterance == self._utterance:
                self.partial = text

        threading.Thread(target=run, daemon=True).start()

    def set_line(self, line: str) -> None:
        """Track what answers the call; hold time counts from the first hold reply."""
        if line not in LINE_KINDS:
            return
        self.line = line
        if line != "hold":
            self.hold_since = None
        elif self.hold_since is None:
            self.hold_since = self.clock()

    @property
    def with_person(self) -> bool:
        """True unless a menu, hold music or a recording is known to be on the line."""
        return self.line in ("", "person")

    @property
    def hold_seconds(self) -> int:
        return int(self.clock() - self.hold_since) if self.hold_since is not None else 0

    def _overtaken(self, epoch: int | None) -> bool:
        """True when the operator took over after an assistant turn began (hold the lock)."""
        return epoch is not None and (self.takeover or epoch != self._epoch)

    def send_keys(self, keys: str, *, epoch: int | None = None) -> KeypadResult | None:
        """Send keypad tones and wait for them; which digits went through.

        ``None`` when the keypad is unavailable or the operator took over this turn.
        Call it off the event loop.
        """
        if self.send_dtmf is None or self.finished or not DTMF_KEYS.fullmatch(keys):
            return None
        with self._lock:  # dispatch and takeover never interleave
            if self._overtaken(epoch):
                return None
            job = self.send_dtmf(keys)
            if isinstance(job, KeypadJob):
                self._keypad_job = job
        if not isinstance(job, KeypadJob):
            return KeypadResult(keys)
        try:
            job.wait(KEYPAD_SECONDS + len(keys) * KEYPAD_DIGIT_SECONDS)
        except FutureTimeout:
            logger.warning("Keypad tones timed out for a %d-digit sequence", len(keys))
        except Exception as error:  # noqa: BLE001 - any failure leaves the rest unsent
            logger.warning("Could not send keypad tones: %s", type(error).__name__)
        finally:
            with self._lock:
                if self._keypad_job is job:
                    self._keypad_job = None
        sent, in_flight = job.stop()  # one consistent snapshot; nothing more is sent
        uncertain = keys[sent] if in_flight and sent < len(keys) else ""
        return KeypadResult(keys[:sent], uncertain)

    def press(self, keys: str) -> bool:
        """Send keypad tones to the other side of the call; True once all went through."""
        result = self.send_keys(keys)
        return result is not None and result.sent == keys

    def record_request(self, messages: list[dict[str, str]]) -> None:
        """Keep the latest model request so the operator can inspect it."""
        self.last_request = {"turn": self.next_turn, "messages": messages}

    def coach(self, text: str) -> None:
        """Append an operator note the dialogue must take into account."""
        note = text.strip()
        if note:
            self.coach_notes.append(note)

    def status(self) -> dict[str, object]:
        return {
            **self.description,
            "elapsed": int(self.clock() - self._started) if self._started is not None else 0,
            "language": self.language,
            "languages": self.languages,
            "recording": self.recording is not None,
            "keypad": self.send_dtmf is not None,
            "translation": self.translate_to,
            "line": self.line,
            "hold_seconds": self.hold_seconds,
            "music_skipped": self.music_skipped,
            "hold_alert": bool(
                self.hold_alert_seconds
                and self.hold_since is not None
                and self.hold_seconds >= self.hold_alert_seconds
            ),
            "greeting_pending": self.greeting_pending,
            "end_reason": self.end_reason,
            "outcome": self.outcome,
            "result": self.result,
            "alert": self.alert,
            "issues": list(self.issues.items),
            "listeners": len(self.listeners),
            "takeover": self.takeover,
            "live_text": self.live_text,
            "partial": self.partial,
            "translation_available": self.translate is not None,
            "paused": self.paused,
            "finished": self.finished,
            "speaking": bool(self._outgoing),
            "turns": len(self.turns),
            "stage": (
                "finished"
                if self.finished
                else "paused"
                if self.paused
                else "playback"
                if self._outgoing
                else self._stage
            ),
            "profiles": self.metric_context.get("profiles", {}),
        }

    def complete_report(self) -> None:
        """Ask for the outcome and result a finished conversation lacks. Blocking."""
        self._ended = self.clock()  # the report is not a part of the call
        self._remember_unfinished()
        talked = any(turn["role"] == "agent" and turn["text"] for turn in self.turns)
        if self._report is None or not talked or (self.outcome and self.result):
            return
        try:
            outcome, result = self._report()
        except Exception as error:  # noqa: BLE001 - the transcript is still saved
            logger.warning("Could not get the call report: %s", type(error).__name__)
            return
        self.outcome = self.outcome or outcome
        self.result = {**result, **self.result}

    def check_goal(self) -> None:
        """Let the decision model check the success criteria. Blocking; after the report."""
        judge = self._judge
        if judge is None or not self._has_goal_check():
            return
        outcome = self.outcome
        try:
            judged, criteria = judge(outcome)
        except Exception as error:  # noqa: BLE001 - the main model's outcome stands
            logger.warning("Could not check the goal: %s", describe_failure(error))
            self.judge_failed = True
            return
        with self._lock:
            if self.judge_failed:  # too late: the call is saved without this check
                return
            self.criteria = criteria
            if self.outcome == outcome:  # a late report may have brought another one meanwhile
                self.outcome = judged

    def _has_goal_check(self) -> bool:
        said = any(turn["role"] == "user" and turn["text"] for turn in self.turns)
        return self._judge is not None and said

    def give_up_goal_check(self) -> None:
        """The check took too long: whatever it still finds is ignored."""
        with self._lock:
            self.judge_failed = self._has_goal_check()

    def summary(self) -> dict[str, object]:
        """The call's outcome; a call that ends without one gets the runtime's reason."""
        reason = self.end_reason or "hangup"
        dropped = reason == "hangup" and self.line == "hold"
        # A line lost on hold is "dropped" even after an earlier outcome: worth calling again.
        outcome = (
            "dropped"
            if dropped
            else self.outcome
            or RUNTIME_OUTCOMES.get(reason)
            or ("hung_up" if self.turns else "silent")
        )
        ended = self.clock() if self._ended is None else self._ended
        checked: dict[str, object] = {"criteria": self.criteria} if self.criteria else {}
        if self.judge_failed:
            checked["goal_check"] = "failed"
        return {
            **checked,
            "outcome": outcome,
            "end_reason": reason,
            "result": dict(self.result),
            "alerts": list(self.alerts),
            "seconds": int(ended - self._started) if self._started is not None else 0,
            "turns": sum(turn.get("role") == "user" for turn in self.turns),
            "language": self.language,
            "pause_ms": round(sum(self._pauses) / len(self._pauses)) if self._pauses else None,
        }

    def _speech_ms(self, pcm_8k: bytes) -> float:
        samples = array("h")
        samples.frombytes(pcm_8k[: len(pcm_8k) - (len(pcm_8k) % 2)])
        if _rms(samples) < self.segmenter.speech_rms:
            return 0.0
        return len(samples) * 1000 / self.sample_rate

    def _own_audio(self) -> bool:
        """True while the assistant speaks: what comes in may be its own echo."""
        speaking = self._outgoing or self.clock() < self._echo_until
        return not self.barge_in and not self.takeover and bool(speaking)

    def hear(self, pcm_8k: bytes) -> bool:
        """Note audio on arrival; ``push`` processes it once the current turn is done.

        False for audio to drop: it may only be processed after the assistant has spoken.
        """
        if self._own_audio():
            return False
        self._heard_ms += self._speech_ms(pcm_8k)
        return True

    def _speech_waiting(self) -> bool:
        return self._heard_ms - self._processed_ms >= RESUMED_SPEECH_MS

    def continuing(self) -> bool:
        """True when the other side went on talking while a reply was being prepared."""
        if self._speech is not None and self._speech.audible:
            return False  # already answering
        return self._held_replies < MAX_HELD_REPLIES and self._speech_waiting()

    def say(self, text: str) -> bool:
        """Speak the next part of the reply being written; False when it must wait."""
        speech = self._speech
        if speech is None or speech.dropped or self.continuing():
            return False
        if self._overtaken(speech.epoch):
            return True  # the operator speaks now; the reply is dropped once it is complete
        speech.add(text, self._speak, self.clock, self.continuing)
        return True

    def went_ahead(self) -> bool:
        """After ``say``: False if the other side went on before the reply was heard."""
        return self._speech is None or self._speech.went_ahead()

    def _answer_unfinished(self, pcm_8k: bytes) -> None:
        """Answer a held-back phrase if what followed it was not a phrase of its own."""
        if self._unfinished is None or self.segmenter.active or self._speech_waiting():
            self._quiet_ms = 0.0
            return
        self._quiet_ms += len(pcm_8k) / 2 * 1000 / self.sample_rate
        if self._quiet_ms >= self.segmenter.silence_frames * FRAME_MS:
            self._quiet_ms = 0.0
            self._turn(array("h"))

    def _go_on_after_pause(self, pcm_8k: bytes) -> None:
        """Speak first if a pause cut the assistant off and nobody has said a word since."""
        if (
            not self._cut_off
            or self.paused
            or self.takeover
            or self.finished
            or self._ending
            or self._outgoing
            or (self.greeting_pending and not self.turns)  # the opening has its own wait
            or not self.with_person
            or self.segmenter.active
            or self._speech_waiting()
        ):
            self._resumed_quiet_ms = 0.0
            return
        self._resumed_quiet_ms += len(pcm_8k) / 2 * 1000 / self.sample_rate
        if self._resumed_quiet_ms >= RESUME_QUIET_MS:
            self._resumed_quiet_ms = 0.0
            try:
                self._turn(None)
            finally:
                self._stage = "listening"

    def push(self, pcm_8k: bytes) -> None:
        self._processed_ms += self._speech_ms(pcm_8k)
        if self._started is None:
            self.start()
        elapsed = self.clock() - (self._started if self._started is not None else self.clock())
        if elapsed >= self.max_seconds:
            self.end_reason = self.end_reason or "time_limit"
            self.finished = True
        if self.max_hold_seconds and self.hold_seconds >= self.max_hold_seconds:
            logger.info("Ending the call after the scenario's hold limit")
            self.end_reason = "hold_limit"
            self.stop()
            return
        if (
            self.greeting_pending
            and not self.turns
            and not self.segmenter.active
            and elapsed >= self.greeting_wait
        ):
            self.greet()  # nobody spoke after answering: open the conversation
        if self._own_audio():
            return  # speaking: drop incoming so the agent's own audio cannot interrupt it
        samples = array("h")
        samples.frombytes(pcm_8k[: len(pcm_8k) - (len(pcm_8k) % 2)])
        for utterance in self.segmenter.feed(samples):
            self._utterance += 1
            self._partial_ms, self.partial = 0, ""
            try:
                self._turn(utterance)
            finally:
                self._stage = "listening"
        if self.segmenter.silence_ms == 0:
            self._early = None  # the phrase goes on, or a new one has begun
        self._transcribe_early()
        self._answer_unfinished(pcm_8k)
        self._go_on_after_pause(pcm_8k)
        self._live_partial()

    def poll(self) -> list[bytes]:
        with self._lock:
            frames = list(self._outgoing)
            self._outgoing.clear()
        return frames

    def take_frame(
        self,
        *,
        session_id: str | None = None,
        report: Callable[[dict], None] | None = None,
    ) -> bytes | None:
        """Return exactly one 20 ms frame (real-time pacing) or ``None``.

        A turn's metrics go to ``report`` once it is playing and fully synthesized.
        """
        with self._lock:
            frame = self._outgoing.popleft() if self._outgoing else None
            metrics = self._pending_metrics
            if frame is not None:
                self._echo_until = self.clock() + 0.2
                if metrics is not None and "first_pcm" not in metrics:
                    if metrics["frames_ahead"]:
                        metrics["frames_ahead"] -= 1  # still the phrase before the reply
                    else:
                        metrics["first_pcm"] = self.clock()
                        metrics.pop("frames_ahead")
                        metrics.pop("on_sound")()
            elif self._ending:
                self.finished = True
            if metrics is not None and {"first_pcm", "reply_audio_ms"} <= metrics.keys():
                self._pending_metrics = None
            else:
                metrics = None  # speech is still being synthesized
        if session_id is not None and metrics is not None:
            first, started = metrics.pop("first_pcm"), metrics.pop("started")
            metrics["segment_to_first_pcm_ms"] = round((first - started) * 1000)
            self._pauses.append(self.issues.answered(metrics))
            record = {
                "session": session_id,
                "timestamp": time.time(),
                **self.metric_context,
                **metrics,
            }
            if report is not None:
                report(record)
            logging.getLogger("uvicorn.error").info("call_turn_metrics %s", json.dumps(record))
        return frame

    def _hold_music(self, utterance: array) -> bool:
        """True for hold music, which needs neither speech recognition nor a reply."""
        if self.line != "hold" or len(utterance) * 1000 < MUSIC_MIN_MS * self.sample_rate:
            return False
        frame = self.segmenter.frame
        if quiet_share(utterance, frame, self.segmenter.speech_rms) >= MUSIC_QUIET_SHARE:
            return False
        now = self.clock()
        if now - self._music_checked >= MUSIC_CHECK_SECONDS:
            self._music_checked = now
            return False
        return True

    def _turn(self, utterance: array | None) -> None:
        """Answer one phrase, or go on without one (``None``) after a pause.

        A failed voice service must not drop the call.
        """
        notice = threading.Timer(WAIT_NOTICE_SECONDS, self._say_wait)
        notice.daemon = True
        notice.start()
        try:
            if utterance is None:
                self._go_on()
            else:
                self._take_turn(utterance)
            self._failures = 0
        except Exception as error:  # noqa: BLE001 - the call goes on without this reply
            self._recover(error, waiting=utterance is None)
        finally:
            notice.cancel()

    def _recover(self, error: Exception, *, waiting: bool = False) -> None:
        """Tell the operator and ask the other side to repeat, or end after more failures.

        ``waiting``: they said nothing and wait for us, so there is no next phrase to try.
        """
        self._failures += 1
        reason = describe_failure(error)
        logger.warning("A call turn failed: %s", reason)
        with self._lock:
            self._cut_off = self.paused and not self.takeover
            if self.finished or self._ending or self.takeover or self.paused:
                return
            if self._failures == 1:
                self._raise_alert("service", reason)
            giving_up = self._failures >= MAX_FAILURES
            epoch, pauses = self._epoch, self._pause_count
        # Nobody listens in a menu or on hold; just try again with the next phrase.
        if giving_up or self.line == "person" or (waiting and self.with_person):
            self._say_phrase("failure" if giving_up else "repeat", as_turn=True)
        if giving_up:
            with self._lock:
                self._ending = True
                self.end_reason = self.end_reason or "service_failure"
                if self._overtaken(epoch) or self._pause_count != pauses:
                    self._cancel_hang_up()  # the operator stepped in during the phrase
                    self._cut_off = not self._overtaken(epoch)

    def _raise_alert(self, code: str, note: str) -> None:
        """Ask the operator to step in (hold the lock)."""
        self.alerts.append(code)
        self.issues.add(code, self._turn_index + 1)
        self.alert = {
            "code": code,
            "note": note,
            "seq": len(self.alerts),
            "at": int(self.clock() - self._started) if self._started is not None else 0,
        }

    def _say_wait(self) -> None:
        """Fill a long silence while the reply is still being prepared."""
        speech = self._speech
        if self.line != "person" or (speech is not None and speech.thread is not None):
            return
        if not self.continuing():  # they are talking: there is no silence to fill
            self._say_phrase("wait")

    def prepare_phrases(self) -> None:
        """Synthesize the stock phrases early: they are needed when a service fails."""

        def run() -> None:
            for kind in ("wait", "repeat", "failure"):
                self._phrase_audio(kind)

        if self.phrases is not None:
            threading.Thread(target=run, daemon=True).start()

    def _phrase_audio(self, kind: str) -> tuple[str, array | None]:
        text = self.phrases(kind) if self.phrases is not None else ""
        if text and text not in self._phrase_cache:
            try:
                audio = resample_pcm16(self.synthesize(text), self.tts_rate, self.sample_rate)
            except Exception as error:  # noqa: BLE001 - tried again when it is needed
                logger.warning("Could not prepare a phrase: %s", describe_failure(error))
                return text, None
            self._phrase_cache[text] = audio
        return text, self._phrase_cache.get(text)

    def _say_phrase(self, kind: str, *, as_turn: bool = False) -> None:
        """Play a stock phrase; it needs no model."""
        text, audio = self._phrase_audio(kind)
        if audio is None:
            return
        with self._lock:
            if self.finished or self._ending or self.takeover or self.paused:
                if as_turn and self.paused and not self.takeover:
                    self._cut_off = True
                return
            if kind == "wait" and self._outgoing:
                return  # the reply made it in time
            self._outgoing.extend(pcm_frames(audio, FRAME_SAMPLES))
        if as_turn:
            self.turns.append({"role": "agent", "text": text, "turn": self._turn_index})
            self._queue_translation(len(self.turns) - 1)
            if self.on_turn is not None:
                self.on_turn(self.turns[-1])

    def _transcribe_early(self) -> None:
        """Start recognizing a phrase at its first silence, before it counts as finished."""
        if not self.early_transcription or self._early is not None or self.paused:
            return
        if self.line == "hold" or self.segmenter.silence_ms < EARLY_SILENCE_MS:
            return
        audio, future = self.segmenter.snapshot(), Future()
        if len(audio) < self.segmenter.min_frames * self.segmenter.frame:
            return  # a click, not a phrase
        self._early = (audio, future)

        def run() -> None:
            try:
                future.set_result(self.transcribe(audio))
            except Exception as error:  # noqa: BLE001 - raised where the text is needed
                future.set_exception(error)

        threading.Thread(target=run, daemon=True).start()

    @property
    def recognizing(self) -> bool:
        """True while a phrase that may be over is being recognized."""
        return self._early is not None and not self._early[1].done()

    def _heard_text(self, utterance: array) -> str:
        """The words of a phrase; uses the early result if nothing was added since."""
        early, self._early = self._early, None
        if early is not None and early[0] == utterance:
            return (early[1].result() or "").strip()
        return (self.transcribe(utterance) or "").strip() if utterance else ""

    def _take_turn(self, utterance: array) -> None:
        if self.finished or self._ending:
            return
        if self.paused and not self.takeover:
            self._cut_off = self._cut_off or bool(utterance)  # nobody hears this phrase
            return
        if self.takeover:
            # The operator is talking: record what the other side says, do not answer.
            text = self._heard_text(utterance)
            if text:
                self._hidden_turn("user", text)
            return
        if self._hold_music(utterance):
            self.music_skipped += 1
            return
        if self.barge_in:
            with self._lock:
                self._outgoing.clear()  # barge-in: drop queued playback
                if self._pending_metrics and "first_pcm" not in self._pending_metrics:
                    self._pending_metrics = None  # none of that reply was heard
        self._stage = "stt"
        epoch = self._epoch
        started = self.clock()
        text = self._heard_text(utterance)
        transcribed = self.clock()
        number = self._turn_index + 1
        user, self._unfinished = self._unfinished, None
        if user is not None:
            text = user["text"] = f"{user['text']} {text}".strip()
        elif text:
            user = {"role": "user", "text": text, "turn": number}
            self.turns.append(user)
        else:
            if utterance and self.with_person:
                self.issues.add("unheard", number)
            return
        with self._lock:  # they spoke first: this reply goes on instead
            self._cut_off, self._opening_cut = self.paused and not self.takeover, False
        self._queue_translation(len(self.turns) - 1)
        self.last_utterance_ms = round(len(utterance) * 1000 / self.sample_rate)
        self._stage = "llm"
        target = self.segmenter.silence_frames * FRAME_MS
        metrics = {
            "turn": number,
            "started": started,
            "stt_ms": round((transcribed - started) * 1000),
            "utterance_audio_ms": round(len(utterance) * 1000 / self.sample_rate),
            "vad_silence_target_ms": target,
            # A phrase cut at its longest length ends without silence.
            "silence_ms": self.segmenter.ended_silence_ms if utterance else target,
            "vad_rms_threshold": self.segmenter.speech_rms,
        }
        speech = self._speech = ReplySpeech(epoch, self.clock(), self._pause_count, dict(metrics))
        try:
            self._answer(text, user, speech, metrics)
        finally:
            self._speech = None
            speech.close()

    def _go_on(self) -> None:
        """Continue the conversation after a pause; the other side said nothing."""
        with self._lock:
            if self.paused or self.takeover or self.finished or self._ending:
                return
            opening = self._opening_cut
            self._cut_off = self._opening_cut = False
            epoch, pauses = self._epoch, self._pause_count
        if opening and self.greeting:

            def begin() -> bool:
                """Let them finish if they began to talk meanwhile (called under the lock)."""
                self._cut_off = self._opening_cut = self._speech_waiting()
                return not self._cut_off

            self._stage = "tts"
            self._speak(self.greeting, epoch=epoch, begin=begin)  # say it as it is
            return
        self._stage = "llm"
        started = self.clock()
        metrics = {
            "turn": self._turn_index + 1,
            "started": started,
            "stt_ms": 0,
            "utterance_audio_ms": 0,
            "vad_silence_target_ms": 0,
            "silence_ms": 0,  # nobody asked anything: the quiet second is not a slow reply
            "vad_rms_threshold": self.segmenter.speech_rms,
        }
        speech = self._speech = ReplySpeech(epoch, started, pauses, dict(metrics))
        silent = {"role": "user", "text": "", "turn": self._turn_index + 1}
        try:
            self._answer("", silent, speech, metrics)
        finally:
            self._speech = None
            speech.close()

    def _answer(self, text: str, user: dict, speech: ReplySpeech, metrics: dict) -> None:
        """Get the reply, apply its decisions and speak it."""
        epoch, number = speech.epoch, user["turn"]
        reply = self.reply(text)
        metrics["llm_ms"] = round((self.clock() - speech.asked) * 1000)
        answer = ((reply.text if isinstance(reply, SpokenReply) else reply) or "").strip()
        spoken = reply if isinstance(reply, SpokenReply) else SpokenReply(answer)
        keys, note = spoken.dtmf, spoken.note.strip()
        outcome = spoken.outcome if spoken.outcome in OUTCOMES else ""
        alert = spoken.alert if spoken.alert in ALERTS else ""
        # Checked and applied under the lock a takeover takes: a reply that lost the call
        # to the operator changes nothing (no hold timer, outcome, alert or hang-up).
        with self._lock:
            if spoken.held_back:
                if user["text"]:
                    self._unfinished = user
                elif not self._overtaken(epoch):
                    self._cut_off = True  # they began to talk; go on if it was only noise
                self._held_replies += 1
                if self._held_replies == 1:
                    self.issues.add("hurried", number)
                return
            self._held_replies = 0
            if not answer and not (spoken.end_call and self.paused):
                self._cut_off = False  # the assistant chose to say nothing
            if self._overtaken(epoch):
                # The operator took over meanwhile: their words replace this reply.
                if speech.audible:  # its beginning was already spoken
                    said = {"role": "agent", "text": speech.text.strip(), "turn": number}
                    self.turns.append(said)
                    self._queue_translation(len(self.turns) - 1)
                return
            if spoken.line in LINE_KINDS:
                user["line"] = spoken.line
                self.set_line(spoken.line)
            elif answer and self.line == "hold":
                # The assistant talks to someone, so the hold is over even if the model did
                # not say so; otherwise their speech would be skipped as hold music.
                self.set_line("person")
            if self.with_person and user["text"]:
                self.issues.heard(user["text"], number)
            if spoken.result:
                self.result.update(spoken.result)
            changed = outcome and outcome != self.outcome
            if outcome:
                self.outcome = outcome
            if alert:
                self._raise_alert(alert, note)
            if spoken.end_call and not answer and not keys and not self.paused:
                # A recorded survey or message needs no goodbye: hang up after playback.
                self._ending = True
                self.end_reason = self.end_reason or "assistant"
        if not answer and not keys and not note and not changed and not alert:
            return
        sent = ""
        if keys:
            pressed = self.send_keys(keys, epoch=epoch)
            with self._lock:
                overtaken = self._overtaken(epoch)
            if pressed is None and not overtaken:
                logger.warning("Keypad tones are unavailable for this call")
            elif pressed is not None:
                sent = pressed.sent
                if sent != keys:
                    # Never replay the whole sequence: the menu already took the first digits.
                    self.coach(
                        pressed.describe(keys) + "; do not press the digits already sent again."
                    )
            if overtaken:
                return  # the operator took over meanwhile: no more speech from this turn
        agent = {"role": "agent", "text": answer, "turn": number}
        if sent:
            agent["dtmf"] = sent
        if note:
            agent["note"] = note
        if changed:
            agent["outcome"] = outcome
        if alert:
            agent["alert"] = alert
        self.turns.append(agent)
        self._queue_translation(len(self.turns) - 1)
        if self.on_turn is not None:
            if user["text"]:
                self.on_turn(user)
            self.on_turn(agent)
        self._turn_index += 1
        if not answer:
            return
        if answer == self.greeting:
            self.greeting_pending = False
        self._stage = "tts"
        try:
            if speech.thread is not None:
                speech.finish(answer, spoken.end_call)
                return
            self._speak(
                answer,
                epoch=epoch,
                end_call=lambda: spoken.end_call,
                metrics={**metrics, "end_call": spoken.end_call},
                on_sound=speech.note_sound,
            )
        except Exception:
            with self._lock:
                paused = self.paused or self._pause_count != speech.pauses
                if spoken.end_call and not paused and not self._overtaken(epoch):
                    self._ending = True  # hang up even if the goodbye could not be spoken
                    self.end_reason = self.end_reason or "assistant"
            raise
        finally:
            # Words said again after a pause are repeated on purpose.
            if self.with_person and user["text"]:
                with self._lock:
                    speech.tell_when_heard(lambda: self.issues.said(answer, number))

    def _speak(
        self,
        text: str | Iterable[str],
        *,
        metrics: dict | None = None,
        epoch: int | None = None,
        end_call: Callable[[], bool] = lambda: False,
        begin: Callable[[], bool] = lambda: True,
        on_sound: Callable[[], None] = lambda: None,
    ) -> None:
        """Queue the speech while it is still being synthesized, so it starts sooner.

        The text may come in parts while it is written; ``end_call`` is asked at the end.
        ``begin`` is asked before the first sound and may still cancel the speech;
        ``on_sound`` is told with the first frame played, so never for a discarded reply.
        """
        synth_started = self.clock()
        parts = (text,) if isinstance(text, str) else text
        stream = self.synthesize_stream
        ratio, uneven = divmod(self.tts_rate, self.sample_rate)
        block = 0 if uneven else FRAME_SAMPLES * ratio  # source samples of one line frame
        record: dict | None = None
        silenced = False  # paused meanwhile: never resume in the middle of a phrase
        pauses = 0  # before the first sound
        queued = 0
        pending = array("h")

        def queue(samples: array, last: bool) -> bool:
            """Append audio; False once the operator took over or the call ended."""
            nonlocal record, silenced, queued, pauses
            line = resample_pcm16(samples, self.tts_rate, self.sample_rate)
            frames = pcm_frames(line, FRAME_SAMPLES)
            with self._lock:
                if self.takeover or self._overtaken(epoch) or self.finished:
                    return False
                if frames and not queued and not begin():
                    return False
                if not queued:
                    pauses = self._pause_count
                # The pause may already be over by the time the next part is ready.
                silenced = silenced or self.paused or self._pause_count != pauses
                if not silenced and frames:
                    if record is None and metrics is not None:
                        waited = round((self.clock() - synth_started) * 1000)
                        record = {**metrics, "tts_buffer_ms": waited, "on_sound": on_sound}
                        record["frames_ahead"] = len(self._outgoing)
                        record["output_rate_hz"] = self.sample_rate
                        self._pending_metrics = record
                    self._outgoing.extend(frames)
                    queued += len(frames)
                if last:
                    if record is not None:
                        record["reply_audio_ms"] = queued * FRAME_MS
                        record.setdefault("end_call", end_call())
                    if end_call() and not silenced:
                        # Decided with the last audio: a takeover never inherits this hang-up,
                        # and a goodbye cut by a pause ends nothing.
                        self._ending = True
                        self.end_reason = self.end_reason or "assistant"
                    if queued or silenced:
                        self._cut_off = silenced
                        self._opening_cut = silenced and text == self.greeting
            return True

        for part in parts:
            for chunk in stream(part) if stream is not None else (self.synthesize(part),):
                pending.extend(chunk)
                if block and len(pending) >= block * (1 if queued else SPEECH_BUFFER_FRAMES):
                    ready = len(pending) - len(pending) % block
                    if not queue(pending[:ready], last=False):
                        return
                    del pending[:ready]
            # The next part may take long, or wait for this one to be heard: play it now.
            ready = len(pending) - (len(pending) % block if block else 0)
            if ready:
                if not queue(pending[:ready], last=False):
                    return
                del pending[:ready]
        queue(pending, last=True)


class KeypadError(RuntimeError):
    """The operator's keypad tones stopped part-way; ``sent`` went through."""

    def __init__(self, result: KeypadResult):
        super().__init__("dtmf_failed")
        self.sent = result.sent
        self.uncertain = result.uncertain


class RuntimeRegistry:
    """Keeps live call runtimes so supervision can pause/resume/stop/coach them."""

    def __init__(self) -> None:
        self._runtimes: dict[str, CallRuntime] = {}
        self.last_dial = None
        self.dial = None
        self.reserved = False
        self.closed_dials: deque[str] = deque(maxlen=200)
        self._recent_metrics: deque[dict] = deque(maxlen=200)
        self.save_metrics: Callable[[list[dict]], None] | None = None
        self.save_issues: Callable[[str, list[dict]], None] | None = None
        # Every turn of the calls in progress: a long call outgrows ``_recent_metrics``.
        self._unsaved: dict[str, list[dict]] = {}

    @property
    def busy(self) -> bool:
        return self.reserved or self.dial is not None or bool(self._runtimes)

    def register(self, key: str, runtime: CallRuntime) -> None:
        self._runtimes[key] = runtime
        if self.dial and self.dial.key == key:
            self.dial.connected = True

    def drop(self, key: str, outcome: str = "") -> None:
        runtime = self._runtimes.pop(key, None)
        turns = self._unsaved.pop(key, [])
        if turns and self.save_metrics is not None:
            try:
                self.save_metrics(turns)
            except Exception:
                logger.error("Could not save call timings")
        if runtime is not None:
            runtime.issues.close(lambda items: self._store_issues(key, items))
        if self.dial and self.dial.key == key:
            self.dial.end("finished", outcome)

    def _store_issues(self, key: str, items: list[dict]) -> None:
        if self.save_issues is None:
            return
        try:
            self.save_issues(key, items)
        except Exception:
            logger.error("Could not save call issues")

    def record_metrics(self, record: dict) -> None:
        self._recent_metrics.append(record)
        self._unsaved.setdefault(record["session"], []).append(record)

    def restore_metrics(self, records: Iterable[dict]) -> None:
        """Show the saved turns of earlier calls again after a restart."""
        self._recent_metrics.extend(records)

    def get(self, key: str) -> CallRuntime | None:
        return self._runtimes.get(key)

    def active_keys(self) -> list[str]:
        return list(self._runtimes)

    def metrics(self, since: float = 0) -> dict:
        """Calls in progress and the turns recorded after ``since``, newest first."""
        return {
            "calls": [{"key": key, **runtime.status()} for key, runtime in self._runtimes.items()],
            "turns": [r for r in reversed(self._recent_metrics) if r["timestamp"] > since],
        }

    def control(self, key: str, action: str, text: str = "") -> bool:
        runtime = self._runtimes.get(key)
        if runtime is None:
            return False
        if action == "pause":
            runtime.pause()
        elif action == "resume":
            runtime.resume()
        elif action == "stop":
            runtime.stop()
        elif action == "language":
            return runtime.switch_language(text)
        elif action == "coach":
            runtime.coach(text)
            runtime.note_issue("hint")
        elif action == "translate":
            return runtime.set_translation(text)
        elif action == "takeover":
            runtime.set_takeover(text == "on")
        elif action == "live_text":
            runtime.live_text = text == "on"
            runtime.partial = "" if text != "on" else runtime.partial
        elif action == "dtmf":
            result = runtime.send_keys(text)
            if result is None:
                return False
            if result.sent == text:
                runtime.coach(f"The operator pressed {text} on the keypad.")
            else:
                if result.sent or result.uncertain:
                    runtime.coach("The operator: " + result.describe(text) + ".")
                raise KeypadError(result)
        else:
            return False
        return True


class AudioSocketServer:
    """asyncio AudioSocket server: one ``CallRuntime`` per Asterisk channel."""

    def __init__(
        self,
        host: str,
        port: int,
        runtime_factory: Callable[[MediaSession], CallRuntime | None],
        *,
        read_timeout: float = 30.0,
        frame_interval: float = 0.02,
        registry: RuntimeRegistry | None = None,
        dtmf_sender: Callable[[str, str], Awaitable[None]] | None = None,
    ):
        self.host = host
        self.port = port
        self.runtime_factory = runtime_factory
        self.read_timeout = read_timeout
        self.frame_interval = frame_interval
        self.registry = registry
        self.dtmf_sender = dtmf_sender
        self._server: asyncio.AbstractServer | None = None
        self._calls: set[asyncio.Task] = set()

    async def start(self) -> None:
        self._server = await asyncio.start_server(self._serve, self.host, self.port)

    async def stop(self) -> None:
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None
        # A call hangs up first and prepares its report after that: let it be saved.
        if self._calls:
            await asyncio.wait(self._calls)

    @property
    def sockets(self) -> list:
        return list(self._server.sockets) if self._server else []

    def _keypad(self, key: str, loop: asyncio.AbstractEventLoop) -> Callable[[str], KeypadJob]:
        """Queue key presses on the server loop; one sequence at a time per call.

        Digits go one by one so the job always knows how many were played.
        """
        lock = asyncio.Lock()
        sender = self.dtmf_sender

        async def send(job: KeypadJob) -> None:
            async with lock:
                for digit in job.keys:
                    if not job.begin():
                        return
                    try:
                        await sender(key, digit)
                    except DtmfError as error:
                        job.failed(error.uncertain)  # rejected, or no answer about it
                        raise
                    # Any other failure leaves the digit in flight: its fate is unknown.
                    job.played()

        def queue(keys: str) -> KeypadJob:
            return KeypadJob.schedule(keys, send, loop)

        return queue

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        call = asyncio.create_task(self._handle(reader, writer))
        self._calls.add(call)
        try:
            await call
        finally:
            self._calls.discard(call)

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        session = MediaSession()
        if self.registry is not None:
            # Bind the AudioSocket UUID before starting synthesis or recording.
            try:
                header = await asyncio.wait_for(reader.readexactly(3), 5)
                if header != bytes([TYPE_UUID, 0, 16]):
                    writer.close()
                    return
                session.handle(TYPE_UUID, await asyncio.wait_for(reader.readexactly(16), 5))
            except (TimeoutError, asyncio.IncompleteReadError, ConnectionError):
                writer.close()
                return
            reg = self.registry
            if (
                reg.reserved
                or reg.active_keys()
                or session.uuid in reg.closed_dials
                or (reg.dial and (reg.dial.key != session.uuid or reg.dial.cancelled))
            ):
                writer.close()
                return
        runtime = self.runtime_factory(session)
        if runtime is None:
            logger.warning("Call rejected: selected scenario requires a fresh review")
            writer.close()
            with suppress(ConnectionError):
                await writer.wait_closed()
            return
        buffer = FrameBuffer()
        key = session.uuid or f"session-{id(session)}"
        if self.dtmf_sender is not None and session.uuid:
            runtime.send_dtmf = self._keypad(key, asyncio.get_running_loop())
        if self.registry is not None:
            self.registry.register(key, runtime)
        closing = asyncio.Event()
        incoming: asyncio.Queue[bytes | None] = asyncio.Queue()

        async def receiver() -> None:
            # Keeps reading while a reply is prepared, so the runtime learns at once
            # that the other side went on talking.
            try:
                while not session.terminated and not runtime.finished and not closing.is_set():
                    try:
                        data = await asyncio.wait_for(reader.read(4096), self.read_timeout)
                    except TimeoutError:
                        continue
                    if not data:
                        break
                    for frame_type, payload in buffer.feed(data):
                        if frame_type == TYPE_UUID:
                            if self.registry is None:
                                session.handle(frame_type, payload)
                        elif frame_type == TYPE_TERMINATE:
                            session.handle(frame_type, payload)
                        elif frame_type == TYPE_PCM_8K:
                            session.heartbeat()
                            if runtime.listeners:
                                runtime.broadcast(0, payload)
                            if runtime.recording:
                                runtime.recording.append(runtime.recording.incoming, payload)
                            if runtime.hear(payload):
                                incoming.put_nowait(payload)
            except (ConnectionError, RuntimeError):
                pass
            finally:
                incoming.put_nowait(None)

        async def sender() -> None:
            # Send exactly one 20 ms frame per tick so playback stays real-time;
            # bursting frames overflowed the Asterisk voice queue and broke audio.
            next_at = time.monotonic()
            try:
                while not closing.is_set():
                    if (
                        runtime._started is not None
                        and runtime.clock() - runtime._started >= runtime.max_seconds
                    ):
                        runtime.stop("time_limit")
                    frame = runtime.take_frame(
                        session_id=key,
                        report=self.registry.record_metrics if self.registry else None,
                    )
                    if runtime.finished:
                        writer.close()
                        return
                    writer.write(encode_frame(TYPE_PCM_8K, frame or SILENCE_FRAME))
                    await writer.drain()
                    if runtime.listeners:
                        runtime.broadcast(1, frame or SILENCE_FRAME)
                    if runtime.recording:
                        runtime.recording.append(runtime.recording.outgoing, frame or SILENCE_FRAME)
                    now = time.monotonic()
                    next_at += self.frame_interval
                    if next_at < now:
                        next_at = now + self.frame_interval
                    await asyncio.sleep(next_at - now)
            except (ConnectionError, RuntimeError):
                closing.set()

        sender_task = asyncio.create_task(sender())
        receiver_task: asyncio.Task | None = None
        try:
            await asyncio.to_thread(runtime.start, drain=False)
            runtime.prepare_phrases()
            receiver_task = asyncio.create_task(receiver())
            while not runtime.finished and (payload := await incoming.get()) is not None:
                await asyncio.to_thread(runtime.push, payload)
        except (ConnectionError, RuntimeError):
            pass
        finally:
            closing.set()
            for task in filter(None, (sender_task, receiver_task)):
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task
            writer.close()  # hang up first: the report may take a few seconds
            # One limit for both, so that the call is saved before a stopping app is killed.
            deadline = time.monotonic() + REPORT_SECONDS
            with suppress(TimeoutError, asyncio.CancelledError):
                await asyncio.wait_for(asyncio.to_thread(runtime.complete_report), REPORT_SECONDS)
            try:
                left = max(0.0, deadline - time.monotonic())
                await asyncio.wait_for(asyncio.to_thread(runtime.check_goal), left)
            except (TimeoutError, asyncio.CancelledError):
                runtime.give_up_goal_check()
            summary = runtime.summary()
            if self.registry is not None:
                self.registry.drop(key, str(summary["outcome"]))
            runtime.close()
            runtime.end_listeners()
            if runtime.on_finish is not None:
                try:
                    runtime.on_finish(runtime.turns, summary)
                except Exception:
                    logger.error("Could not save call artifacts")
            with suppress(ConnectionError, RuntimeError):
                await writer.wait_closed()
