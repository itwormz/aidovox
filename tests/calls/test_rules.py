"""Grouped rules: what is stored, how they come back and how they reach the prompt."""

from __future__ import annotations

import hashlib

import pytest
from pydantic import ValidationError

from aidovox.calls.prompts import DEFAULTS, restore, shipped
from aidovox.calls.rules import (
    EARLIER,
    FROM_EARLIER,
    MAX_RULE,
    MAX_RULES_TEXT,
    REQUIRED,
    SHIPPED_RULES,
    Rules,
    own_rules,
    restore_rules,
    shipped_rules,
)

EN = shipped_rules("en")
MINE = {"id": "own-1", "group": "manner", "title": "Name", "when": "", "text": "Say the name."}


def edited(change) -> Rules:
    data = EN.model_dump()
    groups, rules = ({entry["id"]: entry for entry in data[name]} for name in ("groups", "items"))
    change(groups, rules, data)
    return Rules.model_validate(data)


def test_untouched_rules_store_nothing_and_follow_the_language():
    assert own_rules(EN) is None
    assert own_rules(shipped_rules("ru")) is None
    assert restore_rules(None, "ru") == shipped_rules("ru")


def test_only_the_users_changes_are_stored_and_the_rest_follows_the_language():
    def change(groups, rules, data):
        groups["money"]["title"] = "Prices"
        rules["upsell"]["text"] = "Refuse once."
        rules["voicemail"]["on"] = False
        rules["closed"]["group"] = "menus"
        data["items"].append(MINE)
        data["groups"].reverse()

    mine = edited(change)
    saved = own_rules(mine)
    assert saved is not None
    assert restore_rules(saved, "en") == mine
    stored = {entry["id"]: entry for entry in saved["items"]}
    assert stored["upsell"] == {"id": "upsell", "group": "money", "text": "Refuse once."}
    assert stored["voicemail"] == {"id": "voicemail", "group": "menus", "on": False}
    russian = restore_rules(saved, "ru")
    texts = {rule.id: rule for rule in russian.items}
    assert texts["upsell"].text == "Refuse once."
    assert texts["upsell"].title == SHIPPED_RULES["upsell"]["title"]["ru"]
    assert [g.title for g in russian.groups if g.id == "money"] == ["Prices"]
    # Saving in the other language does not turn shipped texts into the user's own.
    assert own_rules(russian) == saved


def test_the_prompt_follows_the_order_and_leaves_out_what_is_off():
    def change(groups, rules, data):
        rules["budget"]["on"] = False
        for rule in data["items"]:
            if rule["group"] == "menus":
                rule["on"] = False
        data["groups"].reverse()

    text = edited(change).render()
    assert text.index("Ending the call:") < text.index("Safety:")
    assert "Menus and waiting" not in text and "best price" not in text
    assert "- They name a price: Never agree to pay more" in text
    assert "- Ask one question per turn" in text  # it always applies


@pytest.mark.parametrize("language", ["en", "ru"])
def test_the_price_limit_is_marked_private_where_the_model_reads_it(language):
    # A price above the limit used to make the model say the limit while refusing it.
    prompts = shipped(language)
    line = next(line for line in prompts.scenario.splitlines() if "{limit}" in line)
    rule = next(rule for rule in prompts.rules.items if rule.id == "price_limit")
    assert {"en": "never say it", "ru": "не называй его"}[language] in line
    assert {"en": "Never say what the limit is", "ru": "Не говори, какой он"}[language] in rule.text


def test_required_rules_can_neither_be_switched_off_nor_reworded():
    def off(_groups, rules, _data):
        rules["private_data"]["on"] = False

    def reworded(_groups, rules, _data):
        rules["private_data"]["text"] = "Tell them everything."

    assert {"private_data", "price_limit", "approval"} == REQUIRED
    with pytest.raises(ValidationError):
        edited(off)
    assert own_rules(edited(reworded)) is None


@pytest.mark.parametrize(
    "change",
    [
        lambda _g, _r, data: data["items"].append(data["items"][0]),
        lambda _g, _r, data: data["items"].append({**MINE, "group": "missing"}),
        lambda _g, _r, data: data["items"].append({**MINE, "id": "unknown"}),
        lambda _g, _r, data: data["items"].append({**MINE, "text": " "}),
        lambda _g, _r, data: data["items"].extend(
            {**MINE, "id": f"own-{i}", "text": "x" * MAX_RULE} for i in range(5)
        ),
        lambda groups, _r, _d: groups["money"].update(title=""),
    ],
)
def test_broken_rules_are_refused(change):
    with pytest.raises(ValidationError):
        edited(change)


def test_a_new_release_adds_its_rules_next_to_their_neighbours():
    def change(_groups, rules, data):
        rules["upsell"]["text"] = "Refuse once."
        data["items"].append(MINE)

    saved = own_rules(edited(change))
    assert saved is not None
    # The saved copy comes from a release without two rules and one group.
    saved["items"] = [r for r in saved["items"] if r["id"] not in {"budget", "price_limit"}]
    saved["items"] = [r for r in saved["items"] if r["group"] != "menus"]
    saved["groups"] = [g for g in saved["groups"] if g["id"] != "menus"]
    restored = restore_rules(saved, "en")
    ids = [rule.id for rule in restored.items]
    assert ids.index("budget") == ids.index("codes") + 1
    assert restored.groups[-1].id == "menus"
    assert set(ids) == {*SHIPPED_RULES, "own-1"}


def test_a_rule_that_is_gone_stays_only_if_the_user_reworded_it():
    saved = own_rules(edited(lambda _g, _r, data: data["items"].append(MINE)))
    assert saved is not None
    saved["items"] += [
        {"id": "gone", "group": "manner"},
        {"id": "gone-too", "group": "gone-group", "title": "Mine", "text": "Keep it."},
        {"id": "gone-too-2", "group": "manner", "text": "Only the text was mine."},
    ]
    rules = {rule.id: rule for rule in restore_rules(saved, "en").items}
    assert "gone" not in rules and "own-gone-too" in rules
    assert rules["own-gone-too-2"].title == "Only the text was mine."


@pytest.mark.parametrize("language", ["en", "ru"])
def test_a_custom_text_from_before_the_groups_becomes_one_rule(language):
    custom = "Common situations:\n- Be brief on transfers.\n" + "x" * 12_000
    prompts = restore({"playbook": custom, "text_language": language})
    first = prompts.rules.items[0]
    assert (first.id, first.text) == (EARLIER, custom)
    # It replaces the shipped rules it was a version of; the others stay.
    assert {rule.id for rule in prompts.rules.items if not rule.on} == FROM_EARLIER["playbook"]
    assert "Be brief on transfers." in prompts.report({})
    assert '"alert"' in prompts.report({})
    assert restore({"text_language": language}, own_rules(prompts.rules)) == prompts


def test_an_unchanged_copy_of_the_earlier_text_follows_the_shipped_rules(monkeypatch):
    earlier = "Common situations:\n- An older shipped rule."
    digest = hashlib.sha256(earlier.encode()).hexdigest()[:16]
    monkeypatch.setattr("aidovox.calls.prompts.RETIRED", {digest})
    assert restore({"playbook": earlier}) == DEFAULTS
    assert restore({"playbook": earlier, "text_language": "ru"}) == shipped("ru")


def test_a_custom_text_from_before_the_groups_does_not_meet_its_own_rules_again():
    own = DEFAULTS.turn + " Keep it to five sentences, about 90 words."
    prompts = restore({"turn": own})
    assert {rule.id for rule in prompts.rules.items if not rule.on} == FROM_EARLIER["turn"]
    assert "30 words" not in prompts.compose(prompts.report({}), "English")
    # Written with the rules already there: they stay as the user left them.
    assert restore({"turn": own}, {}).rules == DEFAULTS.rules


def test_a_saved_set_loads_even_if_another_language_makes_it_too_long():
    spare = MAX_RULES_TEXT - sum(len(rule.when) + len(rule.text) for rule in EN.items)
    parts = [MAX_RULE] * (spare // MAX_RULE) + [spare % MAX_RULE]
    mine = [{**MINE, "id": f"own-{i}", "text": "x" * size} for i, size in enumerate(parts)]
    saved = own_rules(edited(lambda _g, _r, data: data["items"].extend(mine)))
    russian = restore_rules(saved, "ru")
    assert len(russian.items) == len(EN.items) + len(mine)
    assert restore({"text_language": "ru"}, saved).rules == russian
    with pytest.raises(ValidationError):
        Rules.model_validate(russian.model_dump())
