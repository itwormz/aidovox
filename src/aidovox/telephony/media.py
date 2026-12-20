from __future__ import annotations

import time
from array import array
from collections.abc import Callable

from .audiosocket import (
    FRAME_SAMPLES,
    HEARTBEAT_TIMEOUT,
    SAMPLE_RATE,
    MediaSession,
    pcm_frames,
    resample_pcm16,
)

MODEL_RATE = 16_000


def telephony_to_model(pcm_8k: bytes) -> array:
    """Decode 8 kHz AudioSocket PCM into 16 kHz model samples."""
    samples = array("h")
    samples.frombytes(pcm_8k[: len(pcm_8k) - (len(pcm_8k) % 2)])
    return resample_pcm16(samples, SAMPLE_RATE, MODEL_RATE)


def model_to_telephony(samples: array) -> list[bytes]:
    """Resample model audio to 8 kHz and split into AudioSocket frames."""
    return pcm_frames(resample_pcm16(samples, MODEL_RATE, SAMPLE_RATE), FRAME_SAMPLES)


class MediaSupervisor:
    """Tracks AudioSocket sessions and flags those that lost the core heartbeat.

    The core must call `heartbeat()` at least every 500 ms; a session with no
    heartbeat for `timeout` seconds (default 2 s) is reported as expired so the
    caller can close the socket and let Asterisk tear the channel down.
    """

    def __init__(
        self,
        timeout: float = HEARTBEAT_TIMEOUT,
        now: Callable[[], float] = time.monotonic,
    ):
        self.timeout = timeout
        self.now = now
        self._sessions: dict[str, MediaSession] = {}

    def register(self, key: str, session: MediaSession) -> None:
        self._sessions[key] = session

    def heartbeat(self, key: str) -> None:
        session = self._sessions.get(key)
        if session is not None:
            session.heartbeat()

    def drop(self, key: str) -> None:
        self._sessions.pop(key, None)

    def expired(self) -> list[str]:
        return [key for key, session in self._sessions.items() if session.expired(self.timeout)]

    def active(self) -> int:
        return len(self._sessions)
