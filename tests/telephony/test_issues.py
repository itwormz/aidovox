from __future__ import annotations

from array import array

import pytest

from aidovox.telephony.issues import IssueLog, asks_again
from aidovox.telephony.runtime import CallRuntime, RuntimeRegistry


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
    slow = {"turn": 6, "segment_to_first_pcm_ms": 1500, "vad_silence_target_ms": 600}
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
    registry.save_issues = lambda key, issues, _started: saved.append((key, issues))
    registry.register("call", runtime)
    runtime._take_turn(array("h", [900] * 1600))
    registry.control("call", "coach", "Уточни адрес")
    runtime._take_turn(array("h", [900] * 1600))
    runtime.set_takeover(True)
    kinds = [issue["kind"] for issue in runtime.status()["issues"]]
    assert kinds == ["unheard", "hint", "takeover"]
    registry.drop("call")
    assert [(key, len(issues)) for key, issues in saved] == [("call", 3)]
