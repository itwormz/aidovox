from __future__ import annotations

from array import array

import pytest
from support.scripted_call import CallRuntime, RuntimeRegistry

from aidovox.telephony.issues import IssueLog, asks_again
from aidovox.telephony.runtime import SpeechSegmenter


@pytest.mark.parametrize(
    "text",
    [
        "Что?",
        "Повторите, пожалуйста.",
        "Вас плохо слышно, я не расслышала",
        "Sorry?",
        "I didn’t catch that",
        "¿Puede repetir?",
        "No le escucho",
        "Повторіть, будь ласка",
    ],
)
def test_asking_again_is_recognized(text):
    assert asks_again(text)


@pytest.mark.parametrize(
    "text",
    ["Что вас интересует?", "Как вас зовут?", "Извините, мест нет.", "What time?", "Qué día?"],
)
def test_ordinary_questions_are_not(text):
    assert not asks_again(text)


def test_the_log_keeps_kinds_and_turns_only():
    log = IssueLog()
    log.heard("Алло?", 1)
    log.heard("Алло?", 2)
    log.said("Хочу записаться на завтра на десять утра.", 2)
    log.said("Спасибо.", 3)
    log.said("Спасибо.", 4)
    log.said("Хочу записаться на завтра, на десять утра!", 5)
    slow = {"turn": 6, "segment_to_first_pcm_ms": 1500, "silence_ms": 600}
    assert log.answered({**slow, "stt_ms": 200, "llm_ms": 1000}) == 2100
    assert log.answered({**slow, "segment_to_first_pcm_ms": 1400}) == 2000
    assert log.items == [
        {"kind": "reask", "turn": 2},
        {"kind": "repeated", "turn": 5},
        {"kind": "slow", "turn": 6, "stage": "llm"},
    ]


def test_a_call_reports_its_issues():
    heard = iter(["", "Что?"])
    runtime = CallRuntime(
        transcribe=lambda _: next(heard),
        reply=lambda _: "Да.",
        synthesize=lambda _: [0] * 160,
    )
    saved = []
    registry = RuntimeRegistry()
    registry.save_issues = lambda key, issues: saved.append((key, issues))
    registry.register("call", runtime)
    runtime._take_turn(array("h", [900] * 1600))
    registry.control("call", "coach", "Уточни адрес")
    runtime._take_turn(array("h", [900] * 1600))
    runtime.take_over()
    kinds = [issue["kind"] for issue in runtime.status()["issues"]]
    assert kinds == ["unheard", "hint", "takeover"]
    registry.drop("call")
    assert [(key, len(issues)) for key, issues in saved] == [("call", 3)]
    # The translation of the last words may repeat a request after the call has ended.
    runtime.note_issue("retry")
    assert len(saved) == 2
    assert saved[-1][1][-1]["kind"] == "retry"


def test_a_phrase_cut_at_its_longest_length_has_no_silence():
    segmenter = SpeechSegmenter(rate=8000, max_speech_ms=1000)
    loud, quiet = array("h", [900] * 160), array("h", [0] * 160)
    assert [len(phrase) for _ in range(50) for phrase in segmenter.feed(loud)] == [8000]
    assert segmenter.ended_silence_ms == 0
    phrases = [phrase for part in [loud] * 20 + [quiet] * 40 for phrase in segmenter.feed(part)]
    assert len(phrases) == 1 and segmenter.ended_silence_ms == 600


def test_a_reply_that_was_not_heard_is_not_a_repetition():
    def broken(_text):
        raise OSError("no voice")

    said = "Хочу записаться на завтра на десять утра."
    runtime = CallRuntime(transcribe=lambda _: "Да.", reply=lambda _: said, synthesize=broken)
    speech = array("h", [900] * 1600)
    with pytest.raises(OSError):
        runtime._take_turn(speech)
    runtime.synthesize = lambda _: array("h", [500] * 480)
    runtime._take_turn(speech)
    assert runtime.take_frame()
    assert runtime.issues.items == []
    runtime._take_turn(speech)
    assert runtime.take_frame()
    assert [issue["kind"] for issue in runtime.issues.items] == ["repeated"]


def test_a_reply_silenced_by_a_pause_is_not_a_repetition():
    said = "Хочу записаться на завтра на десять утра."

    def paused_meanwhile(_text):
        runtime.pause()
        return array("h", [500] * 480)

    runtime = CallRuntime(
        transcribe=lambda _: "Да.", reply=lambda _: said, synthesize=paused_meanwhile
    )
    speech = array("h", [900] * 1600)
    runtime._take_turn(speech)
    runtime.resume()
    runtime.synthesize = lambda _: array("h", [500] * 480)
    # Queued, but the pause comes before its first frame plays.
    runtime._take_turn(speech)
    runtime.pause()
    runtime.resume()
    runtime._take_turn(speech)
    assert runtime.take_frame()
    assert runtime.issues.items == []


def test_a_reply_behind_a_wait_phrase_counts_from_its_own_first_frame():
    said = "Хочу записаться на завтра на десять утра."
    runtime = CallRuntime(
        transcribe=lambda _: "Да.",
        reply=lambda _: said,
        synthesize=lambda _: array("h", [500] * 480),
    )
    speech = array("h", [900] * 1600)
    runtime._outgoing.extend([b"wait"] * 2)
    runtime._take_turn(speech)
    assert [runtime.take_frame() for _ in range(2)] == [b"wait"] * 2
    runtime.pause()
    runtime.resume()
    runtime._take_turn(speech)
    assert runtime.take_frame()
    assert runtime.issues.items == []
    runtime._take_turn(speech)
    while runtime.take_frame():
        pass
    assert [issue["kind"] for issue in runtime.issues.items] == ["repeated"]


def test_a_reply_dropped_by_barge_in_is_not_counted_with_later_audio():
    said = "Хочу записаться на завтра на десять утра."
    runtime = CallRuntime(
        transcribe=lambda _: "Да.",
        reply=lambda _: said,
        synthesize=lambda _: array("h", [500] * 480),
        barge_in=True,
    )
    speech = array("h", [900] * 1600)
    runtime._take_turn(speech)
    runtime.reply = lambda _: runtime._outgoing.append(b"wait") or ""
    runtime._take_turn(speech)
    assert runtime.take_frame() == b"wait"
    runtime.reply = lambda _: said
    runtime._take_turn(speech)
    assert runtime.take_frame()
    assert runtime.issues.items == []
