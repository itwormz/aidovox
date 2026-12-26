from __future__ import annotations

import json
from pathlib import Path

import pytest
from support.scripted_call import VoiceCallRuntime

from aidovox.calls.dialogue import DisclosureGuard, TaskDialogue
from aidovox.calls.goal import goal_outcome, judged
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


def priced(voice, *, accept, turns=(), **result):
    """A finished call of a scenario with a limit of 500, where the model reports ``result``."""
    task = TaskDocument.from_yaml(Path("templates/call-task.yaml"))
    task.schedule.timezone = "UTC"
    task.authority.monetary_limit.amount = "500"
    task.authority.accept_within_limit = accept
    runtime = VoiceCallRuntime(voice, "a", dialogue=TaskDialogue(task)).factory(None)
    runtime.turns = [
        {"role": "user", "text": "Shall I book it?", "turn": 1},
        {"role": "agent", "text": "Yes, please book it.", "turn": 1},
        *turns,
    ]
    runtime.outcome, runtime.result = "resolved", dict(result)
    return runtime


@pytest.mark.parametrize(
    ("accept", "price", "outcome", "alerts"),
    [
        (False, "450", "partially_resolved", ["price"]),
        (True, "550 EUR", "partially_resolved", ["price"]),
        (True, "450", "resolved", []),
        (False, "none", "resolved", []),
    ],
)
def test_a_price_agreed_against_the_scenario_is_never_a_success(accept, price, outcome, alerts):
    # Both the model's outcome and the met criteria say "resolved".
    runtime = priced(Voice(answers=[0.99] * 4), accept=accept, agreed_price=price)
    runtime.complete_report()
    runtime.check_goal()
    summary = runtime.summary()
    assert (summary["outcome"], summary["alerts"]) == (outcome, alerts)
    assert runtime.summary()["alerts"] == alerts  # asking twice adds nothing


def test_a_price_agreed_with_the_operators_help_is_only_pointed_out():
    said = {"role": "operator", "text": "Yes, book it for 450.", "turn": 1}
    taken = priced(Voice(), accept=False, turns=[said], agreed_price="450")
    coached = priced(Voice(), accept=False, agreed_price="450")
    coached.coach_notes.append("450 is fine, accept it")
    for runtime in (taken, coached):
        assert runtime.summary()["outcome"] == "resolved"
        assert runtime.summary()["alerts"] == ["price"]


def test_the_final_report_must_admit_what_was_agreed():
    voice = Voice(outcome="")
    runtime = priced(voice, accept=False)
    runtime.outcome, sent, chat = "", [], voice.chat

    def asked(account, messages):
        sent.append(messages[-1]["content"])
        return chat(account, messages)

    voice.chat = asked
    runtime.complete_report()
    assert "never write that nothing was agreed" in sent[0]
    assert "We: Yes, please book it." in sent[0]


@pytest.mark.parametrize("known", [False, True])
def test_a_price_missing_from_the_goodbye_is_asked_for_after_the_call(known):
    voice = Voice(active=False)
    asked = []

    def chat(_account, _messages):
        asked.append(1)
        return json.dumps({"text": "", "outcome": "resolved", "result": {"agreed_price": "550"}})

    voice.chat = chat
    said = {"agreed_price": "550"} if known else {"next_step": "The client decides"}
    runtime = priced(voice, accept=False, **said)
    runtime.complete_report()
    assert len(asked) == (0 if known else 1)
    assert runtime.summary()["alerts"] == ["price"]
    assert runtime.summary()["outcome"] == "partially_resolved"


def test_a_voicemail_costs_no_extra_request_for_a_price():
    voice = Voice(active=False)
    asked, chat = [], voice.chat
    voice.chat = lambda *args: asked.append(1) or chat(*args)
    runtime = priced(voice, accept=False, next_step="Call later")
    runtime.outcome = "voicemail"
    runtime.complete_report()
    assert not asked
