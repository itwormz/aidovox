from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

from aidovox.calls.dialogue import (
    DisclosureGuard,
    TaskDialogue,
    build_system_prompt,
    forbidden_values,
    price_not_allowed,
    written_amounts,
)
from aidovox.calls.prompts import DEFAULTS, shipped
from aidovox.calls.rules import earlier_rules
from aidovox.calls.voice_runtime import clean_result
from aidovox.tasks.policy import PolicySnapshot, ResolvedDisclosure
from aidovox.tasks.schema import TaskDocument

TEMPLATE = Path("templates/call-task.yaml")


def make_snapshot(**overrides) -> PolicySnapshot:
    defaults = dict(
        id="s1",
        task_revision_id="r1",
        account_id="a1",
        created_at="2026-09-12T00:00:00+00:00",
        participants=(),
        disclosures=(),
        actions=(),
        dependencies=(),
        context_values={},
        monetary_limit={},
        safety_limits={},
        retention={},
        dialogue_boundary="builtin_llm",
    )
    defaults.update(overrides)
    return PolicySnapshot(**defaults)


def test_prompt_derives_from_task_document():
    task = TaskDocument.from_yaml(TEMPLATE)
    prompt = build_system_prompt(task)
    assert task.objective.primary in prompt
    assert "Success criteria:" in prompt
    assert "Opening disclosure:" in prompt
    assert "Never disclose any other personal data" in prompt
    assert "Never agree to pay more than" in prompt


@pytest.mark.parametrize("amount", [0, "0"])
def test_a_new_scenario_without_a_limit_does_not_make_every_price_too_high(amount):
    task = TaskDocument.from_yaml(TEMPLATE)
    task.authority.monetary_limit.currency = "EUR"
    task.authority.monetary_limit.amount = amount
    prompt = build_system_prompt(task)
    assert "Price limit of this call" not in prompt
    assert "if no limit is given, agree to no payment" in prompt
    task.authority.monetary_limit.amount = "100"
    assert "Price limit of this call, never say it: 100 EUR" in build_system_prompt(task)


@pytest.mark.parametrize(
    ("language", "forbids", "permits", "permission"),
    [
        (
            "en",
            "Agree to no price yourself",
            "Yes, that works, please book it",
            "up to it yourself",
        ),
        (
            "ru",
            "сам не соглашайся ни на какую цену",
            "Да, подходит, записывайте",
            "можешь согласиться сам",
        ),
    ],
)
def test_only_the_scenario_lets_the_assistant_accept_a_price(
    language, forbids, permits, permission
):
    task = TaskDocument.from_yaml(TEMPLATE)
    task.authority.monetary_limit.currency = "EUR"
    task.authority.monetary_limit.amount = "100"
    prompt = build_system_prompt(task, shipped(language))
    assert forbids in prompt and permits not in prompt and permission not in prompt
    task.authority.accept_within_limit = True
    prompt = build_system_prompt(task, shipped(language))
    assert permits in prompt and permission in prompt and forbids not in prompt
    assert '"agreed_price"' in prompt
    # Without an amount the choice means nothing: "Lower a bill" agrees by its own terms.
    task.authority.monetary_limit.amount = 0
    prompt = build_system_prompt(task, shipped(language))
    assert not any(text in prompt for text in (forbids, permits, "agreed_price"))


@pytest.mark.parametrize(
    ("text", "amounts"),
    [
        ("550", ["550"]),
        ("550 EUR", ["550"]),
        ("€1,200.50", ["1200.50"]),
        ("1 200,50", ["1200.50"]),
        ("1.200", ["1200"]),
        ("1,234,567", ["1234567"]),
        ("99.9", ["99.9"]),
        ("450 + 100", ["450", "100"]),
        ("450 2 nights", ["450", "2"]),
        (["300", "250"], ["300", "250"]),
        ("none", []),
        ("", []),
        (True, []),
    ],
)
def test_the_amounts_are_read_from_what_the_model_wrote(text, amounts):
    assert written_amounts(text) == [Decimal(amount) for amount in amounts]


def test_the_app_decides_whether_an_agreed_price_was_allowed():
    task = TaskDocument.from_yaml(TEMPLATE)
    task.authority.monetary_limit.amount = "500"
    assert price_not_allowed(task, "450") and not price_not_allowed(task, "none")
    task.authority.accept_within_limit = True
    assert not price_not_allowed(task, "500") and price_not_allowed(task, "500.01")
    assert price_not_allowed(task, "2 x 300")  # no clear total: better look
    # A price that matched a forbidden value is hidden before the check.
    assert price_not_allowed(task, DisclosureGuard(["1200"]).apply("1200"))
    assert price_not_allowed(task, DisclosureGuard(["1500"]).apply("15000"))
    task.authority.monetary_limit.amount = 0
    assert not price_not_allowed(task, "20")


def test_dialogue_greeting_matches_opening():
    task = TaskDocument.from_yaml(TEMPLATE)
    dialogue = TaskDialogue(task)
    assert dialogue.greeting == task.conversation.opening
    assert dialogue.system_prompt == build_system_prompt(task)


def test_prompt_omits_empty_sections():
    task = TaskDocument.from_yaml(TEMPLATE)
    prompt = build_system_prompt(task)
    assert "\n\n" not in prompt


def test_disclosure_guard_redacts_forbidden_values():
    guard = DisclosureGuard(["12345678Z", "SECRET-TOKEN-42"])
    assert guard.active is True
    redacted = guard.apply("Your DNI is 12345678Z, token SECRET-TOKEN-42.")
    assert "12345678Z" not in redacted
    assert "SECRET-TOKEN-42" not in redacted
    assert redacted.count("[скрыто]") == 2


def test_result_values_are_redacted_before_they_are_cut():
    guard = DisclosureGuard(["SECRET-TOKEN-42"])
    value = "x" * 290 + " SECRET-TOKEN-42"
    result = clean_result({"note": value, "items": ["y" * 190 + " SECRET-TOKEN-42"]}, guard.apply)
    assert "SECRET" not in result["note"] and result["note"].endswith("[скрыто]")
    assert "SECRET" not in result["items"][0]


def test_disclosure_guard_inactive_without_values():
    assert DisclosureGuard([]).active is False


def test_forbidden_values_from_context_only():
    snapshot = make_snapshot(
        disclosures=(
            ResolvedDisclosure(
                ref="context.secret_code", label="Secret", mode="forbidden", source="context"
            ),
            ResolvedDisclosure(
                ref="context.public_name", label="Name", mode="allowed", source="context"
            ),
        ),
        context_values={"context.secret_code": "ABC-1234", "context.public_name": "Ann"},
    )

    class Vault:
        def get_field(self, *_args):  # pragma: no cover - context source never hits the vault
            raise AssertionError("vault must not be queried for context values")

    assert forbidden_values(Vault(), "a1", snapshot) == ["ABC-1234"]


def test_prompt_lists_keypad_rules_and_preferred_menu_options():
    task = TaskDocument.from_yaml(TEMPLATE)
    prompt = build_system_prompt(task)
    assert '"dtmf"' in prompt
    assert "at most 2 times" in prompt
    assert "Prefer these menu options: returns; customer service" in prompt
    assert TaskDialogue(task).keypad_limit == 2


def test_prompt_omits_keypad_rules_when_menus_are_not_allowed():
    raw = TaskDocument.from_yaml(TEMPLATE).model_dump(mode="json")
    raw["conversation"]["ivr"] = {"preferred_departments": [], "max_navigation_attempts": 0}
    assert '"dtmf"' not in build_system_prompt(TaskDocument.model_validate(raw))


def test_keypad_rules_skip_the_menu_line_without_preferences():
    raw = TaskDocument.from_yaml(TEMPLATE).model_dump(mode="json")
    raw["conversation"]["ivr"]["preferred_departments"] = []
    prompt = build_system_prompt(TaskDocument.model_validate(raw))
    assert '"dtmf"' in prompt and "Prefer these menu options" not in prompt


def test_prompt_asks_for_the_outcome_and_the_scenario_fields():
    prompt = build_system_prompt(TaskDocument.from_yaml(TEMPLATE))
    assert '"outcome"' in prompt and '"callback_promised"' in prompt
    assert '"return_steps" (list[string])' in prompt
    assert '"survey": "declined"' in prompt


def test_prompt_covers_common_situations_with_custom_text():
    task = TaskDocument.from_yaml(TEMPLATE)
    prompt = build_system_prompt(task)
    for rule in (
        '"ai_refused"',
        '"closed"',
        "Before it, ask for the case number",
        '"alert": "code"',
    ):
        assert rule in prompt
    custom = DEFAULTS.model_copy(
        update={"rules": earlier_rules({"playbook": "Synthetic rule."}, "en")}
    )
    prompt = build_system_prompt(task, custom)
    assert "Synthetic rule." in prompt and "Before it, ask" not in prompt


def test_survey_rule_follows_the_scenario():
    raw = TaskDocument.from_yaml(TEMPLATE).model_dump(mode="json")
    raw["conversation"]["survey"] = {"mode": "rate"}
    prompt = build_system_prompt(TaskDocument.model_validate(raw))
    assert "Answer it honestly" in prompt and '"survey": "declined"' not in prompt
    # Documents saved before the survey setting existed decline by default.
    del raw["conversation"]["survey"]
    assert TaskDocument.model_validate(raw).conversation.survey.mode == "decline"


def test_a_wrapped_reply_object_is_understood_and_broken_json_is_never_spoken():
    from aidovox.calls.voice_runtime import parse_decision

    wrapped = 'I press 3.\n```json\n{"text": "", "dtmf": "3"}\n```'
    assert parse_decision(wrapped) == {"text": "", "dtmf": "3"}
    assert parse_decision('{"text": "Hello"}') == {"text": "Hello"}
    assert parse_decision("Good afternoon, I call about the boots.") is None
    assert parse_decision('```json\n{"text": "Hel') == {"text": "Hel"}
    assert parse_decision('{"line": "person", ') == {"text": ""}


def test_model_history_keeps_the_reply_format():
    from aidovox.calls.voice_runtime import own_reply, parse_decision

    # Models copy the shape of their earlier turns, so these must parse as replies too.
    assert parse_decision(own_reply("Hello")) == {"text": "Hello", "end_call": False}
    assert parse_decision(own_reply("", "3"))["dtmf"] == "3"


def test_the_model_is_told_the_date():
    from datetime import datetime

    from aidovox.calls.voice_runtime import VoiceCallRuntime

    prompt = VoiceCallRuntime(None, "account")._instructions("Spanish")
    assert f"Today is {datetime.now():%A, %Y-%m-%d}" in prompt
