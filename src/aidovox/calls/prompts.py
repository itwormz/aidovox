"""Editable account instructions shared by preview, live calls and diagnostics."""

import json
import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator

TOKEN = re.compile(r"\{([a-z_]+)\}")


SOURCE = Path(__file__).with_name("prompts.json").read_text(encoding="utf-8")
TOKENS = set(TOKEN.findall(json.loads(SOURCE)["scenario"]))


class Prompts(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_min_length=1, str_max_length=12000)
    initial_language: Literal["ru", "en", "es", "uk"] | None = None
    base: str
    greetings: dict[str, str]
    farewells: dict[str, str]
    scenario: str
    turn: str
    language: str
    coach: str
    fallback: str
    loopback: str

    @model_validator(mode="after")
    def check_tokens(self):
        for phrases in (self.greetings, self.farewells):
            if set(phrases) != {"en", "es", "ru", "uk"} or any(
                not v.strip() for v in phrases.values()
            ):
                raise ValueError("Provide four language variants")
        if "{language}" not in self.language or "{note}" not in self.coach:
            raise ValueError("Missing language or note placeholder")
        if "text" not in self.turn or "end_call" not in self.turn:
            raise ValueError("Missing text or end_call")
        if set(TOKEN.findall(self.scenario)) != TOKENS:
            raise ValueError("Keep the scenario placeholders")
        return self

    def greeting(self, code: str) -> str:
        return self.greetings.get(code, self.greetings["en"])

    def farewell(self, code: str) -> str:
        return self.farewells.get(code, self.farewells["en"])

    def render(self, values: dict) -> str:
        lines = []
        for line in self.scenario.splitlines():
            if line.strip() and all(values.get(key) for key in TOKEN.findall(line)):
                lines.append(TOKEN.sub(lambda match: values[match[1]], line))
        return "\n".join(lines)

    def compose(self, system: str, language: str) -> str:
        return "\n".join([system, self.turn, self.language.replace("{language}", language)])


DEFAULTS = Prompts.model_validate_json(SOURCE)


def load_prompts(db, account_id: str) -> Prompts:
    if db is None:
        return DEFAULTS
    row = db.connection.execute(
        "SELECT settings FROM assistant_preferences WHERE account_id=?", (account_id,)
    ).fetchone()
    return Prompts.model_validate_json(row["settings"]) if row else DEFAULTS
