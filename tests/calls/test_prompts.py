from __future__ import annotations

import hashlib
import json

import pytest
from pydantic import ValidationError

from aidovox.calls import prompts as prompts_module
from aidovox.calls.prompts import ALERT_RULE, DEFAULTS, Prompts, load_prompts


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


def test_saved_playbooks_without_alert_are_migrated_on_load(monkeypatch):
    shipped = "Common situations:\n- An older shipped rule."
    custom = "Common situations:\n- Be brief on transfers."
    digest = hashlib.sha256(shipped.encode()).hexdigest()
    monkeypatch.setattr(prompts_module, "SHIPPED_PLAYBOOKS", {digest})

    class Db:
        def __init__(self, settings):
            self.connection = self
            self.settings = settings

        def execute(self, *_):
            return self

        def fetchone(self):
            return {"settings": json.dumps(self.settings)}

    saved = DEFAULTS.model_dump()
    assert load_prompts(Db({**saved, "playbook": shipped}), "a").playbook == DEFAULTS.playbook
    migrated = load_prompts(Db({**saved, "playbook": custom}), "a").playbook
    assert migrated.startswith(custom) and migrated.endswith(ALERT_RULE)
    # Even a custom text at the usual limit keeps every word and gains the rule.
    full = "Common situations:\n" + "x" * (12000 - 19)
    assert len(full) == 12000
    kept = load_prompts(Db({**saved, "playbook": full}), "a")
    assert kept.playbook.startswith(full) and kept.playbook.endswith(ALERT_RULE)
    # Saving the settings back, as the editor does, keeps the custom text.
    assert Prompts.model_validate(kept.model_dump()).playbook == kept.playbook
    # New edits still have to keep the field.
    with pytest.raises(ValidationError):
        Prompts.model_validate({**saved, "playbook": custom})
