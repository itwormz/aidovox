"""Whether a finished call met its goal, judged by the optional decision model.

The model answers one yes/no question per success criterion of the scenario; the rules
here turn the answers into the outcome. Without a clear answer the main model's stands.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping

# Above the first the criterion is met, below the second it is not; between, unknown.
MET = 0.7
NOT_MET = 0.3
QUESTION = (
    'By the end of the phone call in `conversation`, is this success criterion met: "{criterion}"?'
)
ANSWERS = {
    "true": "The other side gave or agreed to what the criterion asks for",
    "false": (
        "The criterion was not reached: it was left open, never answered, or the other side "
        "offered only options that were turned down"
    ),
}
SPEAKERS = {"user": "other side", "agent": "assistant", "operator": "operator"}
# Other codes say why the goal could not be reached; the criteria do not change them.
GOAL_OUTCOMES = frozenset({"", "resolved", "partially_resolved"})


def goal_state(goal: str, turns: Iterable[Mapping], redact: Callable[[str], str]) -> dict:
    """What the decision model reads."""
    return {
        "goal": redact(goal),
        "conversation": [
            {"speaker": SPEAKERS.get(turn["role"], "assistant"), "text": redact(turn["text"])}
            for turn in turns
            if turn.get("text")
        ],
    }


def goal_questions(criteria: list[str]) -> dict[str, dict]:
    return {
        f"criterion_{number}": {
            "type": "noul",
            "instructions": QUESTION.replace("{criterion}", text),
            "criteria": ANSWERS,
        }
        for number, text in enumerate(criteria)
    }


def judged(criteria: list[str], answers: Mapping[str, float]) -> list[dict[str, object]]:
    """Each criterion with ``met``: true, false, or ``None`` when the model is unsure."""
    checks: list[dict[str, object]] = []
    for number, text in enumerate(criteria):
        probability = answers[f"criterion_{number}"]
        met = True if probability >= MET else False if probability <= NOT_MET else None
        checks.append({"text": text, "met": met})
    return checks


def goal_outcome(outcome: str, checks: list[dict[str, object]]) -> str:
    """The outcome code after the check; ``outcome`` is the main model's, if it gave one."""
    if outcome not in GOAL_OUTCOMES or not checks:
        return outcome
    met = [check["met"] for check in checks]
    if all(item is True for item in met):
        return "resolved"
    # A call that ended without any outcome keeps its reason, which decides on a repeat.
    return "partially_resolved" if outcome and False in met else outcome
