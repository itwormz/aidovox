from __future__ import annotations

import json
from pathlib import Path

import pytest

from aidovox.calls.dialogue import DisclosureGuard, TaskDialogue
from aidovox.calls.goal import goal_outcome, judged
from aidovox.calls.voice_runtime import VoiceCallRuntime
from aidovox.tasks.schema import TaskDocument
from aidovox.voice.contracts import VoiceError

CRITERIA = ["A price is given", "A visit is booked"]


def checks(*met):
    return [{"text": str(number), "met": item} for number, item in enumerate(met)]


@pytest.mark.parametrize(
    ("outcome", "met", "expected"),
    [
        ("partially_resolved", [True, True], "resolved"),
        ("", [True, True], "resolved"),
        ("resolved", [True, False], "partially_resolved"),
        ("resolved", [None, False], "partially_resolved"),
        # An unsure model leaves the decision to the main one.
        ("resolved", [True, None], "resolved"),
        ("partially_resolved", [True, None], "partially_resolved"),
        # A dropped call keeps its reason, so it can still be repeated.
        ("", [True, False], ""),
        ("callback_promised", [True, True], "callback_promised"),
        ("resolved", [], "resolved"),
    ],
)
def test_criteria_settle_the_outcome(outcome, met, expected):
    assert goal_outcome(outcome, checks(*met)) == expected


def test_probabilities_become_yes_no_or_unknown():
    answers = {"criterion_0": 0.7, "criterion_1": 0.3, "criterion_2": 0.5}
    assert [item["met"] for item in judged(["a", "b", "c"], answers)] == [True, False, None]


class Voice:
    """The dialogue model and the decision model of a call."""

    def __init__(self, answers=(0.9, 0.9), active=True, outcome="partially_resolved"):
        self.answers, self.active, self.outcome = answers, active, outcome
        self.asked = []

    def is_active(self, _account, component):
        return component == "decision" and self.active

    def chat(self, _account, _messages):
        return json.dumps({"text": "", "outcome": self.outcome, "result": {"price": "30"}})

    def decide(self, _account, state, questions):
        self.asked.append((state, questions))
        if self.answers is None:
            raise VoiceError("decision_failed")
        return dict(zip(questions, self.answers, strict=True))


def finished(voice, turns=(("agent", "Hello"), ("user", "It costs 30, ask Ann Secret."))):
    task = TaskDocument.from_yaml(Path("templates/call-task.yaml"))
    task.schedule.timezone = "UTC"
    task.objective.success_criteria = CRITERIA
    guard = DisclosureGuard(["Ann Secret"])
    runtime = VoiceCallRuntime(voice, "a", dialogue=TaskDialogue(task), guard=guard).factory(None)
    runtime.turns = [{"role": role, "text": text, "turn": 1} for role, text in turns]
    runtime.complete_report()
    runtime.check_goal()
    return runtime.summary()


def test_the_decision_model_settles_a_finished_call():
    voice = Voice()
    summary = finished(voice)
    assert summary["outcome"] == "resolved"
    assert summary["criteria"] == [{"text": text, "met": True} for text in CRITERIA]
    [(state, questions)] = voice.asked
    assert [line["speaker"] for line in state["conversation"]] == ["assistant", "other side"]
    assert CRITERIA[1] in questions["criterion_1"]["instructions"]
    assert "Ann Secret" not in json.dumps(state)


@pytest.mark.parametrize(
    "voice", [Voice(active=False), Voice(outcome="voicemail")], ids=["off", "other outcome"]
)
def test_the_decision_model_is_not_asked_without_need(voice):
    summary = finished(voice)
    assert summary["outcome"] == voice.outcome
    assert not voice.asked
    assert "criteria" not in summary and "goal_check" not in summary


def test_nobody_spoke_so_there_is_nothing_to_check():
    voice = Voice()
    finished(voice, turns=[("agent", "Hello")])
    assert not voice.asked


def test_a_failed_check_keeps_the_main_models_outcome():
    summary = finished(Voice(answers=None))
    assert summary["outcome"] == "partially_resolved"
    assert summary["goal_check"] == "failed" and "criteria" not in summary


def test_an_outcome_that_arrives_during_the_check_is_kept():
    voice = Voice(outcome="")
    task = TaskDocument.from_yaml(Path("templates/call-task.yaml"))
    task.schedule.timezone = "UTC"
    runtime = VoiceCallRuntime(voice, "a", dialogue=TaskDialogue(task)).factory(None)
    runtime.turns = [{"role": "user", "text": "Call you tomorrow.", "turn": 1}]
    decide = voice.decide

    def late(*args):
        runtime.outcome = "callback_promised"
        return decide(*args)

    voice.decide = late
    runtime.check_goal()
    assert runtime.summary()["outcome"] == "callback_promised"
