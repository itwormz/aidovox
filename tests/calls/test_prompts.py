from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime

import pytest
from pydantic import ValidationError

from aidovox.calls import prompts as prompts_module
from aidovox.calls.prompts import (
    ALERT_RULES,
    DEFAULTS,
    SHIPPED,
    Prompts,
    load_prompts,
    own_texts,
    restore,
    shipped,
)
from aidovox.calls.voice_runtime import VoiceCallRuntime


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
    older = "Common situations:\n- An older shipped rule."
    custom = "Common situations:\n- Be brief on transfers."
    digest = hashlib.sha256(older.encode()).hexdigest()[:16]
    monkeypatch.setattr(prompts_module, "RETIRED", {digest})

    class Db:
        def __init__(self, settings):
            self.connection = self
            self.settings = settings

        def execute(self, *_):
            return self

        def fetchone(self):
            return {"settings": json.dumps(self.settings)}

    saved = DEFAULTS.model_dump()
    assert load_prompts(Db({**saved, "playbook": older}), "a").playbook == DEFAULTS.playbook
    migrated = load_prompts(Db({**saved, "playbook": custom}), "a").playbook
    assert migrated.startswith(custom) and migrated.endswith(ALERT_RULES["en"])
    # Even a custom text at the usual limit keeps every word and gains the rule.
    full = "Common situations:\n" + "x" * (12000 - 19)
    assert len(full) == 12000
    kept = load_prompts(Db({**saved, "playbook": full}), "a")
    assert kept.playbook.startswith(full) and kept.playbook.endswith(ALERT_RULES["en"])
    # Saving the settings back, as the editor does, keeps the custom text.
    assert Prompts.model_validate(kept.model_dump()).playbook == kept.playbook
    # New edits still have to keep the field.
    with pytest.raises(ValidationError):
        Prompts.model_validate({**saved, "playbook": custom})


def test_russian_instructions_keep_the_protocol_of_the_english_ones():
    """Only the prose is translated: placeholders, fields and codes are the same."""
    marks = re.compile(r'\{[a-z_]+\}|"[a-z_]+"|\b(?:end_call|dtmf)\b')
    for key, english in SHIPPED["en"].items():
        if isinstance(english, str):
            russian = SHIPPED["ru"][key]
            assert set(marks.findall(russian)) == set(marks.findall(english)) - {'"operator"'}, key
            assert re.search("[а-я]", russian), key
    assert len(shipped("ru").playbook.splitlines()) == len(DEFAULTS.playbook.splitlines())


def test_only_the_users_own_texts_are_stored_and_the_rest_follows_the_language():
    mine = DEFAULTS.model_copy(
        update={"base": "Be brief.", "greetings": {**DEFAULTS.greetings, "en": "Hi."}}
    )
    saved = own_texts(mine.model_dump())
    assert saved == {"base": "Be brief.", "greetings": {"en": "Hi."}}
    russian = restore({**saved, "text_language": "ru"})
    assert (russian.base, russian.greeting("en")) == ("Be brief.", "Hi.")
    assert russian.greeting("ru") == DEFAULTS.greeting("ru")
    assert russian.turn == SHIPPED["ru"]["turn"]
    # A full copy saved by an earlier release switches too.
    assert restore({**DEFAULTS.model_dump(), "text_language": "ru"}) == shipped("ru")


def test_russian_instructions_name_the_language_and_the_day_in_russian():
    prompts = shipped("ru")
    system = prompts.compose("", "Spanish")
    assert "на этом языке: испанский" in system and "Spanish" not in system
    now = datetime(2030, 1, 2, 9, 5)
    assert prompts.today(now) == "Сегодня среда, 2030-01-02, у нас 09:05."
    assert DEFAULTS.today(now) == "Today is Wednesday, 2030-01-02, 09:05 on our side."
    assert '"line": "person"' in prompts.pending_opening


def test_going_on_after_a_pause_is_asked_once_and_not_remembered():
    asked = []

    class Voice:
        def chat(self, _account, messages):
            asked.append(messages)
            return '{"text": "So, is tomorrow possible?"}'

    runtime = VoiceCallRuntime(Voice(), "a").factory(None)
    runtime.coach("Ask about tomorrow")
    assert runtime.reply("").text == "So, is tomorrow possible?"
    assert asked[0][-1] == {"role": "user", "content": DEFAULTS.after_pause}
    assert "Ask about tomorrow" in asked[0][-2]["content"]
    runtime.reply("Yes.")
    spoken = [line["content"] for line in asked[1]]
    assert DEFAULTS.after_pause not in spoken and "" not in spoken
    assert DEFAULTS.after_pause != shipped("ru").after_pause
