"""The assistant's rules for common situations: grouped, sortable, one short text each."""

import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, model_validator

ID = r"^[a-z0-9_-]{1,48}$"
OWN = "own-"  # starts the id of everything the user added
EARLIER = "own-earlier"  # the single text that held all of this up to 0.0.7
MAX_RULE = 13_000  # that text was allowed to be this long
MAX_RULES = 300
MAX_RULES_TEXT = 60_000
# A saved set must load even if another language or a release made it longer.
STORED = {"stored": True}
SHIPPED_GROUPS = json.loads(Path(__file__).with_name("rules.json").read_text(encoding="utf-8"))
SHIPPED_RULES = {rule["id"]: rule for group in SHIPPED_GROUPS for rule in group["rules"]}
# Replace the price rule in a scenario with a price limit, by what the scenario allows.
PRICE_RULES = SHIPPED_RULES["price_limit"]["with_limit"]
REQUIRED = {key for key, rule in SHIPPED_RULES.items() if rule.get("required")}
# The texts these rules were part of up to 0.0.7; a custom one already has its own version.
# The rules that protect codes and keyed-in data stay on all the same.
FROM_EARLIER = {
    "playbook": {
        "upsell",
        "no_guess",
        "misheard",
        "no_option",
        "callback_offer",
        "voicemail",
        "ai_refused",
        "holder",
        "transfer",
        "other_channel",
        "call_later",
        "closed",
    },
    "scenario": {"third_person", "off_topic"},
    "turn": {
        "short",
        "clarify_once",
        "unconfirmed",
        "no_new_question",
        "wrong_person",
        "repeat_back",
        "spell",
        "not_too_early",
    },
}
EARLIER_TITLE = {
    "en": ("My earlier instructions", "Your own text from before the rules had groups"),
    "ru": ("Мои прежние инструкции", "Ваш текст, написанный до появления групп"),
}


class RuleGroup(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)
    id: str = Field(pattern=ID)
    title: str = Field(min_length=1, max_length=80)
    hint: str = Field(default="", max_length=160)


class Rule(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)
    id: str = Field(pattern=ID)
    group: str = Field(pattern=ID)
    title: str = Field(min_length=1, max_length=120)
    # The situation; empty for a rule that always applies.
    when: str = Field(default="", max_length=300)
    text: str = Field(min_length=1, max_length=MAX_RULE)
    on: bool = True


class Rules(BaseModel):
    """Everything in the order of the screen, which is also the order in the prompt."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    groups: list[RuleGroup] = Field(max_length=40)
    items: list[Rule]

    @model_validator(mode="after")
    def check(self, info: ValidationInfo):
        groups = {group.id for group in self.groups}
        if len(groups) != len(self.groups) or len({r.id for r in self.items}) != len(self.items):
            raise ValueError("Rules and groups need different ids")
        for rule in self.items:
            if rule.group not in groups:
                raise ValueError("A rule points to a missing group")
            if rule.id not in SHIPPED_RULES and not rule.id.startswith(OWN):
                raise ValueError("Unknown rule")
        if REQUIRED - {rule.id for rule in self.items if rule.on}:
            raise ValueError("Required rules stay on")
        size = sum(len(rule.when) + len(rule.text) for rule in self.items)
        if info.context != STORED and (len(self.items) > MAX_RULES or size > MAX_RULES_TEXT):
            raise ValueError("The rules are too long")
        return self

    def render(self, texts: dict[str, str] | None = None) -> str:
        """The rules as the model reads them; ``texts`` replaces some of them by id."""
        texts = texts or {}
        lines = []
        for group in self.groups:
            rules = [rule for rule in self.items if rule.group == group.id and rule.on]
            if rules:
                lines.append(f"{group.title}:")
                for rule in rules:
                    text = texts.get(rule.id, rule.text)
                    lines.append(f"- {rule.when}: {text}" if rule.when else f"- {text}")
        return "\n".join(line for text in lines for line in text.splitlines() if line.strip())


def shipped_rules(language: str | None) -> Rules:
    code = language or "en"

    def words(entry: dict, *names: str) -> dict:
        return {name: entry[name][code] for name in names}

    return Rules.model_validate(
        {
            "groups": [{"id": g["id"], **words(g, "title", "hint")} for g in SHIPPED_GROUPS],
            "items": [
                {"id": rule["id"], "group": group["id"], **words(rule, "title", "when", "text")}
                for group in SHIPPED_GROUPS
                for rule in group["rules"]
            ],
        }
    )


def own_rules(rules: Rules) -> dict | None:
    """The user's order, switches and texts; None when nothing differs from the shipped set.

    A text equal to the shipped one is left out, so it follows the interface language and
    improves with new releases.
    """
    shipped_groups = {group["id"]: group for group in SHIPPED_GROUPS}

    def own_words(entry: BaseModel, shipped: dict | None, *names: str) -> dict:
        words = {name: getattr(entry, name) for name in names}
        if shipped is None:
            return words
        return {name: text for name, text in words.items() if text not in shipped[name].values()}

    saved = {
        "groups": [
            {"id": g.id, **own_words(g, shipped_groups.get(g.id), "title", "hint")}
            for g in rules.groups
        ],
        "items": [
            {"id": rule.id, "group": rule.group}
            | ({} if rule.on else {"on": False})
            | (
                {}
                if rule.id in REQUIRED
                else own_words(rule, SHIPPED_RULES.get(rule.id), "title", "when", "text")
            )
            for rule in rules.items
        ],
    }
    untouched = {
        "groups": [{"id": group["id"]} for group in SHIPPED_GROUPS],
        "items": [
            {"id": rule["id"], "group": group["id"]}
            for group in SHIPPED_GROUPS
            for rule in group["rules"]
        ],
    }
    return None if saved == untouched else saved


def restore_rules(saved: dict | None, language: str | None) -> Rules:
    """The user's rules over the shipped ones, with the rules this release has added."""
    if not saved:
        return shipped_rules(language)
    shipped = shipped_rules(language).model_dump()
    known_groups = {group["id"]: group for group in shipped["groups"]}
    known = {rule["id"]: rule for rule in shipped["items"]}
    groups = [
        group
        for entry in saved["groups"]
        if "title" in (group := {**known_groups.get(entry["id"], {}), **entry})
    ]

    def group_for(name: str) -> str:
        if any(group["id"] == name for group in groups):
            return name
        if name in known_groups or not groups:
            groups.append(known_groups.get(name) or shipped["groups"][0])
            return groups[-1]["id"]
        return groups[0]["id"]

    items = []
    for entry in saved["items"]:
        rule = {**known.get(entry["id"], {}), **entry}
        if "text" not in rule:
            continue  # shipped once, its text never changed by the user and gone since
        rule.setdefault("title", rule["text"][:80])  # its name went with the shipped rule
        if rule["id"] not in known and not rule["id"].startswith(OWN):
            rule["id"] = OWN + rule["id"]  # the user's wording of a rule that is gone
        items.append({**rule, "group": group_for(rule["group"])})
    present = {rule["id"] for rule in items}
    before = None
    for rule in shipped["items"]:
        if rule["id"] not in present:
            place = next((i + 1 for i, r in enumerate(items) if r["id"] == before), len(items))
            items.insert(place, {**rule, "group": group_for(rule["group"])})
        before = rule["id"]
    return Rules.model_validate({"groups": groups, "items": items}, context=STORED)


def earlier_rules(own: dict, language: str | None) -> Rules:
    """Rules for settings from before the groups, where custom texts already hold some of them."""
    rules = shipped_rules(language)
    held = set().union(*(ids for key, ids in FROM_EARLIER.items() if key in own))
    groups = list(rules.groups)
    items = [rule.model_copy(update={"on": rule.id not in held}) for rule in rules.items]
    if text := own.get("playbook"):
        title, hint = EARLIER_TITLE[language or "en"]
        groups.insert(0, RuleGroup(id=EARLIER, title=title, hint=hint))
        items.insert(0, Rule(id=EARLIER, group=EARLIER, title=title, text=text))
    return Rules(groups=groups, items=items)
