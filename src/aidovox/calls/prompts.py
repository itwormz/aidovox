"""Editable account instructions shared by preview, live calls and diagnostics."""

import hashlib
import json
import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

TOKEN = re.compile(r"\{([a-z_]+)\}")
MAX_TEXT = 12000


SOURCE = Path(__file__).with_name("prompts.json").read_text(encoding="utf-8")
TOKENS = set(TOKEN.findall(json.loads(SOURCE)["scenario"]))
IVR_TOKENS = {"attempts", "departments"}
# Settings saved before these templates existed get the shipped text.
IVR_DEFAULT = json.loads(SOURCE)["ivr"]
TRANSLATE_DEFAULT = json.loads(SOURCE)["translate"]
HOLD_DEFAULT = json.loads(SOURCE)["hold"]
OUTCOME_DEFAULT = json.loads(SOURCE)["outcome"]
SURVEY_DEFAULT = json.loads(SOURCE)["survey"]
SURVEY_RATE_DEFAULT = json.loads(SOURCE)["survey_rate"]
PLAYBOOK_DEFAULT = json.loads(SOURCE)["playbook"]
# The rule that tells the model when to add "alert"; saved custom playbooks get it appended.
ALERT_RULE = next(line for line in PLAYBOOK_DEFAULT.splitlines() if '"alert"' in line)
# A playbook has room for that rule on top of the usual limit, so migration keeps custom text.
PLAYBOOK_MAX = MAX_TEXT + len(ALERT_RULE) + 1
# Shipped playbooks from before "alert" (sha256); saved copies get the current text.
SHIPPED_PLAYBOOKS = {"e39e74cea3c041caab2b63c2d4506ed68d4da8a73af3db432f170203c8da3a1a"}


class Prompts(BaseModel):
    model_config = ConfigDict(
        extra="forbid", frozen=True, str_min_length=1, str_max_length=MAX_TEXT
    )
    initial_language: Literal["ru", "en", "es", "uk"] | None = None
    base: str
    greetings: dict[str, str]
    farewells: dict[str, str]
    scenario: str
    turn: str
    ivr: str = Field(default=IVR_DEFAULT)
    hold: str = Field(default=HOLD_DEFAULT)
    outcome: str = Field(default=OUTCOME_DEFAULT)
    survey: str = Field(default=SURVEY_DEFAULT)
    survey_rate: str = Field(default=SURVEY_RATE_DEFAULT)
    # Reactions to common situations: transfers, menus, refusals, closed offices.
    playbook: str = Field(default=PLAYBOOK_DEFAULT, max_length=PLAYBOOK_MAX)
    language: str
    coach: str
    translate: str = Field(default=TRANSLATE_DEFAULT)
    fallback: str
    loopback: str

    @model_validator(mode="after")
    def check_tokens(self):
        for phrases in (self.greetings, self.farewells):
            if set(phrases) != {"en", "es", "ru", "uk"} or any(
                not v.strip() for v in phrases.values()
            ):
                raise ValueError("Provide four language variants")
        if any("{language}" not in text for text in (self.language, self.translate)) or (
            "{note}" not in self.coach
        ):
            raise ValueError("Missing language or note placeholder")
        if "text" not in self.turn or "end_call" not in self.turn:
            raise ValueError("Missing text or end_call")
        if set(TOKEN.findall(self.scenario)) != TOKENS:
            raise ValueError("Keep the scenario placeholders")
        if "dtmf" not in self.ivr or set(TOKEN.findall(self.ivr)) != IVR_TOKENS:
            raise ValueError("Keep dtmf and the keypad placeholders")
        if '"line"' not in self.hold or '"hold"' not in self.hold:
            raise ValueError('Keep the "line" and "hold" fields')
        if '"outcome"' not in self.outcome or set(TOKEN.findall(self.outcome)) != {"fields"}:
            raise ValueError('Keep "outcome" and the fields placeholder')
        if any('"survey"' not in text for text in (self.survey, self.survey_rate)):
            raise ValueError('Keep the "survey" field')
        if '"alert"' not in self.playbook:
            raise ValueError('Keep the "alert" field')
        return self

    def greeting(self, code: str) -> str:
        return self.greetings.get(code, self.greetings["en"])

    def farewell(self, code: str) -> str:
        return self.farewells.get(code, self.farewells["en"])

    def render(self, values: dict, template: str | None = None) -> str:
        lines = []
        for line in (self.scenario if template is None else template).splitlines():
            if line.strip() and all(values.get(key) for key in TOKEN.findall(line)):
                lines.append(TOKEN.sub(lambda match: values[match[1]], line))
        return "\n".join(lines)

    def keypad(self, attempts: int, departments: list[str]) -> str:
        """Keypad rules for menus; empty when the scenario allows no key presses."""
        if attempts <= 0:
            return ""
        values = {"attempts": str(attempts), "departments": "; ".join(departments)}
        return self.render(values, self.ivr)

    def report(self, fields: dict[str, str], survey: str = "decline") -> str:
        """Common situations, how the model reports the outcome and answers a rating request."""
        values = {"fields": ", ".join(f'"{name}" ({kind})' for name, kind in fields.items())}
        rating = self.survey_rate if survey == "rate" else self.survey
        return "\n".join([self.playbook, self.render(values, self.outcome), rating])

    def compose(self, system: str, language: str) -> str:
        language_rule = self.language.replace("{language}", language)
        return "\n".join([system, self.turn, self.hold, language_rule])


DEFAULTS = Prompts.model_validate_json(SOURCE)


def load_prompts(db, account_id: str) -> Prompts:
    if db is None:
        return DEFAULTS
    row = db.connection.execute(
        "SELECT settings FROM assistant_preferences WHERE account_id=?", (account_id,)
    ).fetchone()
    return Prompts.model_validate(migrate(json.loads(row["settings"]))) if row else DEFAULTS


def migrate(settings: dict) -> dict:
    """Bring saved settings up to the current rules without losing custom text.

    New edits are validated strictly; only stored settings are adjusted here.
    """
    playbook = settings.get("playbook")
    if isinstance(playbook, str) and '"alert"' not in playbook:
        if hashlib.sha256(playbook.encode()).hexdigest() in SHIPPED_PLAYBOOKS:
            settings = {k: v for k, v in settings.items() if k != "playbook"}
        else:
            settings = {**settings, "playbook": playbook.rstrip() + "\n" + ALERT_RULE}
    return settings
