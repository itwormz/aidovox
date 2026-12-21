from __future__ import annotations

import pytest
from pydantic import ValidationError

from aidovox.calls.prompts import DEFAULTS, Prompts


def test_saved_settings_from_before_new_templates_get_the_shipped_text():
    saved = Prompts.model_validate(DEFAULTS.model_dump(exclude={"ivr", "translate", "hold"}))
    assert (saved.ivr, saved.translate, saved.hold) == (
        DEFAULTS.ivr,
        DEFAULTS.translate,
        DEFAULTS.hold,
    )


def test_translation_template_keeps_the_language_placeholder():
    with pytest.raises(ValidationError):
        Prompts.model_validate({**DEFAULTS.model_dump(), "translate": "Translate this."})


@pytest.mark.parametrize(
    "ivr",
    [
        "Press keys at most {attempts} times. Prefer {departments}.",
        "Return dtmf at most {attempts} times.",
    ],
)
def test_menu_rules_keep_dtmf_and_placeholders(ivr):
    with pytest.raises(ValidationError):
        Prompts.model_validate({**DEFAULTS.model_dump(), "ivr": ivr})


def test_keypad_rules_render_limit_and_options():
    text = DEFAULTS.keypad(4, ["billing", "operator"])
    assert "at most 4 times" in text
    assert text.endswith("Prefer these menu options: billing; operator")
    assert DEFAULTS.keypad(0, ["billing"]) == ""


def test_line_rules_reach_every_call_prompt():
    assert DEFAULTS.hold in DEFAULTS.compose("System.", "English")
    saved = Prompts.model_validate(DEFAULTS.model_dump(exclude={"hold"}))
    assert saved.hold == DEFAULTS.hold
    with pytest.raises(ValidationError):
        Prompts.model_validate({**DEFAULTS.model_dump(), "hold": "Wait quietly on hold."})


def test_outcome_rules_list_scenario_fields_only_when_there_are_some():
    text = DEFAULTS.report({"refund": "string"})
    assert '"outcome"' in text and text.count('"refund" (string)') == 1
    assert "scenario fields" not in DEFAULTS.report({})
    assert DEFAULTS.survey in DEFAULTS.report({})
    assert DEFAULTS.survey_rate in DEFAULTS.report({}, "rate")
    assert DEFAULTS.playbook in DEFAULTS.report({})


def test_saved_settings_get_the_outcome_and_survey_templates():
    saved = Prompts.model_validate(
        DEFAULTS.model_dump(exclude={"outcome", "survey", "survey_rate", "playbook"})
    )
    assert (saved.outcome, saved.survey, saved.survey_rate, saved.playbook) == (
        DEFAULTS.outcome,
        DEFAULTS.survey,
        DEFAULTS.survey_rate,
        DEFAULTS.playbook,
    )


@pytest.mark.parametrize(
    "change",
    [
        {"outcome": "Report how the call went: {fields}"},
        {"outcome": 'Add "outcome" with a code.'},
        {"survey": "Decline every survey."},
        {"survey_rate": "Rate every survey 5."},
        {"playbook": "Handle transfers politely."},
    ],
)
def test_outcome_and_survey_templates_keep_their_fields(change):
    with pytest.raises(ValidationError):
        Prompts.model_validate({**DEFAULTS.model_dump(), **change})
