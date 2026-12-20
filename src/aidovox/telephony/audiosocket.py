from __future__ import annotations

import math
import struct
import time
from array import array
from collections.abc import Callable

HEADER = struct.Struct("!BH")

TYPE_TERMINATE = 0x00
TYPE_UUID = 0x01
TYPE_DTMF = 0x03
TYPE_PCM_8K = 0x10

SAMPLE_RATE = 8_000
FRAME_SAMPLES = 160  # 20 ms at 8 kHz
HEARTBEAT_INTERVAL = 0.5
HEARTBEAT_TIMEOUT = 2.0


def encode_frame(frame_type: int, payload: bytes = b"") -> bytes:
    return HEADER.pack(frame_type, len(payload)) + payload


class FrameBuffer:
    """Incrementally splits a byte stream into AudioSocket frames."""

    def __init__(self) -> None:
        self._buffer = bytearray()

    def feed(self, data: bytes) -> list[tuple[int, bytes]]:
        self._buffer.extend(data)
        frames: list[tuple[int, bytes]] = []
        while len(self._buffer) >= HEADER.size:
            frame_type, length = HEADER.unpack(self._buffer[: HEADER.size])
            if len(self._buffer) < HEADER.size + length:
                break
            payload = bytes(self._buffer[HEADER.size : HEADER.size + length])
            del self._buffer[: HEADER.size + length]
            frames.append((frame_type, payload))
        return frames


def resample_pcm16(samples: array, source_rate: int, target_rate: int) -> array:
    """Linear resampling between 8 kHz telephony and 16 kHz model audio."""
    if source_rate == target_rate or not samples:
        return array("h", samples)
    ratio = target_rate / source_rate
    length = max(1, int(round(len(samples) * ratio)))
    output = array("h", [0] * length)
    for index in range(length):
        position = index / ratio
        left = min(int(position), len(samples) - 1)
        right = min(left + 1, len(samples) - 1)
        fraction = position - left
        output[index] = int(samples[left] * (1 - fraction) + samples[right] * fraction)
    return output


def frame_rms(frame: bytes) -> float:
    if not frame:
        return 0.0
    samples = array("h")
    samples.frombytes(frame[: len(frame) - (len(frame) % 2)])
    if not samples:
        return 0.0
    return math.sqrt(sum(sample * sample for sample in samples) / len(samples))


class MediaSession:
    """State machine for one AudioSocket connection. Outbound DTMF goes via AMI."""

    def __init__(self, now: Callable[[], float] = time.monotonic):
        self.now = now
        self.uuid: str | None = None
        self.dtmf: list[str] = []
        self.inbound = bytearray()
        self.terminated = False
        self.last_heartbeat = now()

    def handle(self, frame_type: int, payload: bytes) -> None:
        if frame_type == TYPE_UUID and len(payload) == 16:
            self.uuid = payload.hex()
        elif frame_type == TYPE_DTMF:
            self.dtmf.append(payload.decode("ascii", errors="replace"))
        elif frame_type == TYPE_PCM_8K:
            self.inbound.extend(payload)
        elif frame_type == TYPE_TERMINATE:
            self.terminated = True

    def heartbeat(self) -> None:
        self.last_heartbeat = self.now()

    def expired(self, timeout: float = HEARTBEAT_TIMEOUT) -> bool:
        return self.now() - self.last_heartbeat > timeout


def pcm_frames(samples: array, frame_samples: int = FRAME_SAMPLES) -> list[bytes]:
    frames: list[bytes] = []
    for start in range(0, len(samples), frame_samples):
        chunk = samples[start : start + frame_samples]
        if len(chunk) < frame_samples:
            chunk = array("h", list(chunk) + [0] * (frame_samples - len(chunk)))
        frames.append(chunk.tobytes())
    return frames
