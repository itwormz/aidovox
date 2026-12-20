"""Real-time call runtime: Asterisk AudioSocket <-> STT/LLM/TTS.

The runtime is split into testable, dependency-injected pieces:

- ``SpeechSegmenter`` turns a stream of 8 kHz PCM into utterances using a simple
  energy VAD (no external model needed).
- ``CallRuntime`` handles turn-taking: transcribe an utterance, ask the dialogue
  for a reply, synthesize it and queue 8 kHz frames for playback. Speaking can be
  interrupted (barge-in) and the call is bounded by ``max_seconds``.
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
import threading
import time
from array import array
from collections import deque
from collections.abc import Callable, Sequence
from contextlib import suppress
from dataclasses import dataclass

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

logger = logging.getLogger(__name__)

FRAME_MS = 20
MODEL_RATE = 16_000
DEFAULT_TTS_RATE = 24_000
SPEECH_RMS = 400.0
SILENCE_FRAME = b"\x00" * (FRAME_SAMPLES * 2)


def _rms(samples: array) -> float:
    if not samples:
        return 0.0
    return math.sqrt(sum(sample * sample for sample in samples) / len(samples))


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
        self._buffer = array("h")
        self._active = False
        self._silence = 0
        if len(utterance) < self.min_frames * self.frame:
            return None
        return utterance


@dataclass(frozen=True)
class SpokenReply:
    text: str
    end_call: bool = False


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
        max_seconds: float = 300.0,
        clock: Callable[[], float] = time.monotonic,
        on_turn: Callable[[dict[str, str]], None] | None = None,
        barge_in: bool = False,
        language: str = "",
        languages: Sequence[str] = (),
        prompt: Callable[[str], str] | None = None,
        description: dict | None = None,
        metric_context: dict | None = None,
        recording: Recording | None = None,
        on_finish: Callable[[list[dict[str, str]]], None] | None = None,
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
        self._echo_until = 0.0
        self._lock = threading.Lock()
        self._pending_metrics: dict | None = None
        self.metric_context = metric_context or {}
        self._turn_index = 0
        self._stage = "listening"

    def start(self, *, drain: bool = True) -> list[bytes]:
        self._started = self.clock()
        if self.greeting:
            self._stage = "tts"
            try:
                self._speak(self.greeting)
            finally:
                self._stage = "listening"
        return self.poll() if drain else []

    def pause(self) -> None:
        """Stop playback and ignore caller turns until ``resume``."""
        self.paused = True
        with self._lock:
            self._outgoing.clear()
            self._pending_metrics = None

    def resume(self) -> None:
        self.paused = False

    def stop(self) -> None:
        """End the call; the server closes the socket so Asterisk hangs up."""
        self.finished = True
        with self._lock:
            self._outgoing.clear()
            self._pending_metrics = None

    @property
    def next_turn(self) -> int:
        return self._turn_index + 1

    def view_prompt(self) -> str:
        return self._prompt(self.language) if self._prompt else ""

    def switch_language(self, language: str) -> bool:
        if language not in self.languages:
            return False
        self.language = language
        return True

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

    def push(self, pcm_8k: bytes) -> None:
        if self._started is None:
            self.start()
        elapsed = self.clock() - (self._started if self._started is not None else self.clock())
        if elapsed >= self.max_seconds:
            self.finished = True
        if not self.barge_in and (self._outgoing or self.clock() < self._echo_until):
            return  # speaking: drop incoming so the agent's own audio cannot interrupt it
        samples = array("h")
        samples.frombytes(pcm_8k[: len(pcm_8k) - (len(pcm_8k) % 2)])
        for utterance in self.segmenter.feed(samples):
            try:
                self._turn(utterance)
            finally:
                self._stage = "listening"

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

        A finished turn's metrics go to ``report`` along with its first frame.
        """
        with self._lock:
            if not self._outgoing:
                if self._ending:
                    self.finished = True
                return None
            self._echo_until = self.clock() + 0.2
            frame = self._outgoing.popleft()
            metrics, self._pending_metrics = self._pending_metrics, None
        if session_id is not None and metrics is not None:
            started = metrics.pop("started")
            metrics["segment_to_first_pcm_ms"] = round((self.clock() - started) * 1000)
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

    def _turn(self, utterance: array) -> None:
        if self.paused or self.finished or self._ending:
            return
        if self.barge_in:
            with self._lock:
                self._outgoing.clear()  # barge-in: drop queued playback
        self._stage = "stt"
        started = self.clock()
        text = (self.transcribe(utterance) or "").strip()
        transcribed = self.clock()
        if not text:
            return
        self.turns.append({"role": "user", "text": text})
        self._stage = "llm"
        reply = self.reply(text)
        replied = self.clock()
        answer = ((reply.text if isinstance(reply, SpokenReply) else reply) or "").strip()
        if not answer:
            return
        self.turns.append({"role": "agent", "text": answer})
        if self.on_turn is not None:
            self.on_turn(self.turns[-2])
            self.on_turn(self.turns[-1])
        self._stage = "tts"
        self._turn_index += 1
        self._speak(
            answer,
            metrics={
                "turn": self._turn_index,
                "started": started,
                "stt_ms": round((transcribed - started) * 1000),
                "llm_ms": round((replied - transcribed) * 1000),
                "utterance_audio_ms": round(len(utterance) * 1000 / self.sample_rate),
                "vad_silence_target_ms": self.segmenter.silence_frames * FRAME_MS,
                "vad_rms_threshold": self.segmenter.speech_rms,
                "end_call": isinstance(reply, SpokenReply) and reply.end_call,
            },
        )
        if isinstance(reply, SpokenReply) and reply.end_call:
            with self._lock:
                self._ending = True

    def _speak(self, text: str, *, metrics: dict | None = None) -> None:
        synth_started = self.clock()
        if self.synthesize_stream is not None:
            samples = array("h")
            for chunk in self.synthesize_stream(text):
                samples.extend(chunk)
        else:
            samples = self.synthesize(text)
        resampled = resample_pcm16(array("h", samples), self.tts_rate, self.sample_rate)
        frames = pcm_frames(resampled, FRAME_SAMPLES)
        with self._lock:
            if not self.paused and not self.finished:
                self._outgoing.extend(frames)
                if frames and metrics is not None:
                    self._pending_metrics = {
                        **metrics,
                        "tts_buffer_ms": round((self.clock() - synth_started) * 1000),
                        "reply_audio_ms": len(frames) * FRAME_MS,
                        "output_rate_hz": self.sample_rate,
                    }


class RuntimeRegistry:
    """Keeps live call runtimes so supervision can pause/resume/stop/coach them."""

    def __init__(self) -> None:
        self._runtimes: dict[str, CallRuntime] = {}
        self.last_dial = None
        self.dial = None
        self.reserved = False
        self.closed_dials: deque[str] = deque(maxlen=200)
        self._recent_metrics: deque[dict] = deque(maxlen=200)

    @property
    def busy(self) -> bool:
        return self.reserved or self.dial is not None or bool(self._runtimes)

    def register(self, key: str, runtime: CallRuntime) -> None:
        self._runtimes[key] = runtime
        if self.dial and self.dial.key == key:
            self.dial.connected = True

    def drop(self, key: str) -> None:
        self._runtimes.pop(key, None)
        if self.dial and self.dial.key == key:
            self.dial.end("finished")

    def record_metrics(self, record: dict) -> None:
        self._recent_metrics.append(record)

    def get(self, key: str) -> CallRuntime | None:
        return self._runtimes.get(key)

    def active_keys(self) -> list[str]:
        return list(self._runtimes)

    def metrics(self) -> dict:
        return {
            "calls": [{"key": key, **runtime.status()} for key, runtime in self._runtimes.items()],
            "turns": list(reversed(self._recent_metrics)),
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
    ):
        self.host = host
        self.port = port
        self.runtime_factory = runtime_factory
        self.read_timeout = read_timeout
        self.frame_interval = frame_interval
        self.registry = registry
        self._server: asyncio.AbstractServer | None = None

    async def start(self) -> None:
        self._server = await asyncio.start_server(self._handle, self.host, self.port)

    async def stop(self) -> None:
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None

    @property
    def sockets(self) -> list:
        return list(self._server.sockets) if self._server else []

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
        if self.registry is not None:
            self.registry.register(key, runtime)
        closing = asyncio.Event()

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
                        runtime.stop()
                    frame = runtime.take_frame(
                        session_id=key,
                        report=self.registry.record_metrics if self.registry else None,
                    )
                    if runtime.finished:
                        writer.close()
                        return
                    writer.write(encode_frame(TYPE_PCM_8K, frame or SILENCE_FRAME))
                    await writer.drain()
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
        try:
            await asyncio.to_thread(runtime.start, drain=False)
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
                        continue
                    if frame_type == TYPE_TERMINATE:
                        session.handle(frame_type, payload)
                        continue
                    if frame_type == TYPE_PCM_8K:
                        session.heartbeat()
                        if runtime.recording:
                            runtime.recording.append(runtime.recording.incoming, payload)
                        await asyncio.to_thread(runtime.push, payload)
        except (ConnectionError, RuntimeError):
            pass
        finally:
            closing.set()
            sender_task.cancel()
            with suppress(asyncio.CancelledError):
                await sender_task
            if self.registry is not None:
                self.registry.drop(key)
            if runtime.on_finish is not None and (runtime.turns or runtime.recording):
                try:
                    runtime.on_finish(runtime.turns)
                except Exception:
                    logger.error("Could not save call artifacts")
            try:
                writer.close()
                await writer.wait_closed()
            except (ConnectionError, RuntimeError):
                pass
