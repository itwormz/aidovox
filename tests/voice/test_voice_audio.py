from __future__ import annotations

import math
from array import array

from support.scripted_call import answering, drive

from aidovox.voice.audio import (
    VadConfig,
    encode_pcm16_wav,
    frame_dbfs,
    segment_speech,
    split_sentences,
    trim_silence,
)
from aidovox.voice.queue import SegmentedTtsQueue

RATE = 16000


def tone(count: int, amplitude: float = 0.3, frequency: float = 440.0) -> array:
    return array(
        "h",
        [
            int(amplitude * 32767 * math.sin(2 * math.pi * frequency * index / RATE))
            for index in range(count)
        ],
    )


def silence(count: int) -> array:
    return array("h", [0] * count)


def test_segment_speech_finds_single_turn():
    samples = silence(int(RATE * 0.3)) + tone(int(RATE * 0.5)) + silence(int(RATE * 0.6))
    segments = segment_speech(samples, VadConfig(sample_rate=RATE))
    assert len(segments) == 1
    start, end = segments[0]
    assert abs(start - int(RATE * 0.3)) < int(RATE * 0.06)
    assert abs(end - int(RATE * 0.8)) < int(RATE * 0.12)
    assert len(trim_silence(samples, VadConfig(sample_rate=RATE))) < len(samples)


def test_silence_only_has_no_segments():
    assert segment_speech(silence(RATE), VadConfig(sample_rate=RATE)) == []
    assert frame_dbfs(silence(160)) <= -100


def test_split_sentences():
    assert split_sentences("One. Two! Three?") == ["One.", "Two!", "Three?"]
    assert split_sentences("no punctuation") == ["no punctuation"]
    assert split_sentences("") == []


def test_encode_pcm16_wav_round_trip():
    data = encode_pcm16_wav(tone(160), RATE)
    assert data[:4] == b"RIFF" and data[8:12] == b"WAVE"


def test_segmented_queue_stops_on_barge_in():
    rendered: list[str] = []
    queue = SegmentedTtsQueue(answering(lambda text: rendered.append(text) or text.encode()))
    calls = {"count": 0}

    def should_stop() -> bool:
        calls["count"] += 1
        return calls["count"] > 2

    result = drive(queue.run("One. Two. Three.", should_stop))
    assert rendered == ["One."]
    assert result.interrupted is True
    assert result.segments == [b"One."]


def test_segmented_queue_renders_all_without_barge_in():
    queue = SegmentedTtsQueue(answering(str.encode))
    result = drive(queue.run("One. Two."))
    assert result.interrupted is False
    assert result.segments == [b"One.", b"Two."]
