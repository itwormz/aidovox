from __future__ import annotations

import io
import math
import sys
import wave
from array import array
from dataclasses import dataclass

from .contracts import VoiceError


def decode_pcm16_wav(data: bytes) -> tuple[int, int, array]:
    try:
        with wave.open(io.BytesIO(data), "rb") as handle:
            channels = handle.getnchannels()
            width = handle.getsampwidth()
            rate = handle.getframerate()
            frames = handle.getnframes()
            raw = handle.readframes(frames)
    except (wave.Error, EOFError) as error:
        raise VoiceError("invalid_audio") from error
    if width != 2 or rate <= 0 or not raw:
        raise VoiceError("unsupported_audio_format")
    samples = array("h")
    samples.frombytes(raw[: len(raw) - (len(raw) % 2)])
    if sys.byteorder == "big":
        samples.byteswap()
    return rate, channels, samples


def encode_pcm16_wav(samples: array, rate: int, channels: int = 1) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(channels)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(samples.tobytes())
    return buffer.getvalue()


def frame_dbfs(samples: array) -> float:
    if not samples:
        return -120.0
    rms = math.sqrt(sum(sample * sample for sample in samples) / len(samples))
    if rms <= 0:
        return -120.0
    return 20 * math.log10(rms / 32768)


@dataclass(frozen=True)
class VadConfig:
    sample_rate: int = 16000
    frame_ms: int = 20
    speech_dbfs: float = -35.0
    silence_ms: int = 400
    min_speech_ms: int = 200


def segment_speech(samples: array, config: VadConfig) -> list[tuple[int, int]]:
    """Return (start, end) sample offsets of speech turns using an energy VAD."""
    frame_size = max(1, int(config.sample_rate * config.frame_ms / 1000))
    min_speech_frames = max(1, config.min_speech_ms // config.frame_ms)
    silence_frames = max(1, config.silence_ms // config.frame_ms)
    segments: list[tuple[int, int]] = []
    start: int | None = None
    speech_run = 0
    silence_run = 0
    offset = 0
    while offset < len(samples):
        frame = samples[offset : offset + frame_size]
        offset += frame_size
        speaking = frame_dbfs(frame) >= config.speech_dbfs
        if speaking:
            speech_run += 1
            silence_run = 0
            if start is None and speech_run >= min_speech_frames:
                start = offset - frame_size * speech_run
        else:
            silence_run += 1
            speech_run = 0
            if start is not None and silence_run >= silence_frames:
                segments.append((start, offset - frame_size * silence_run))
                start = None
    if start is not None:
        segments.append((start, len(samples)))
    return segments


def trim_silence(samples: array, config: VadConfig) -> array:
    segments = segment_speech(samples, config)
    if not segments:
        return array("h")
    return samples[segments[0][0] : segments[-1][1]]


def split_sentences(text: str) -> list[str]:
    segments: list[str] = []
    current = ""
    for character in text:
        current += character
        if character in ".!?\n":
            if current.strip():
                segments.append(current.strip())
            current = ""
    if current.strip():
        segments.append(current.strip())
    return segments
