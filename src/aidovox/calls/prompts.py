"""Editable account instructions shared by preview, live calls and diagnostics."""

import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..voice.voices import Gender
from .rules import (
    PRICE_RULES,
    STORED,
    Rules,
    earlier_rules,
    own_rules,
    restore_rules,
    shipped_rules,
)

TOKEN = re.compile(r"\{([a-z_]+)\}")
MAX_TEXT = 12000


def _read(name: str) -> dict:
    return json.loads(Path(__file__).with_name(name).read_text(encoding="utf-8"))


ENGLISH = _read("prompts.json")
# The Russian set has the instructions only: greetings and farewells already cover every language.
SHIPPED = {"en": ENGLISH, "ru": {**ENGLISH, **_read("prompts.ru.json")}}
TOKENS = set(TOKEN.findall(ENGLISH["scenario"]))
IVR_TOKENS = {"attempts", "departments"}
# Texts of earlier releases (sha256, 16 digits). Older versions saved every text, also the ones
# nobody had changed; such copies follow the shipped text again.
RETIRED = {
    "1fbe02e2f57b2fac",
    "59620a8b06ea1b79",
    "7f45f29356b3a282",
    "62065f0aab553361",
    "e61bfaa154a33be4",
    "3fbcb917e7efe072",
    "80337c1130fd23b0",
    "9ff6539691f22aed",
    "05bb66f168a1c43d",
    "156ad150a6c31c2b",
    "60e7c51eae136b7c",
    "3deb325fc8d1f79d",
    "e39e74cea3c041ca",
    "55e9d0191430f86a",
    "fbddccee6cb5c3c5",
    "2e598d4f25e94ef6",
    "7ed468c803ebf6fb",
    "b33ee67f76be9fb7",
    "a07906572b634d8d",
    "344527206ea6997b",
    "83b9e4a135e0b192",
}
LANGUAGE_NAMES_RU = {
    "Russian": "русский",
    "English": "английский",
    "Ukrainian": "украинский",
    "Spanish": "испанский",
}
WEEKDAYS_RU = ("понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье")
PENDING_OPENING = {
    "en": (
        'The opening line has not been spoken yet. If a person is speaking now, set "line": '
        '"person" and leave "text" empty: the opening line is spoken for you.'
    ),
    "ru": (
        'Первая фраза ещё не прозвучала. Если сейчас говорит человек, укажи "line": "person" '
        'и оставь "text" пустым: первую фразу произнесут за тебя.'
    ),
}

AFTER_PAUSE = {
    "en": (
        "[Not the other side's words: the call was paused and now goes on; they are waiting. "
        "Your last reply was cut off or not heard, and anything they said meanwhile was lost. "
        "Go on in one or two short sentences: say what matters from that reply again; if you "
        "were waiting for an answer, ask them to repeat it; if you were saying goodbye, ask if "
        "there is anything else. Never ask again about what is already agreed. If the operator "
        "gave a new instruction that is not carried out yet, do that first. Do not greet them "
        "again or mention the pause.]"
    ),
    "ru": (
        "[Это не слова собеседника: звонок стоял на паузе и теперь продолжается, собеседник "
        "ждёт. Твоя последняя реплика оборвалась или не прозвучала, а сказанное за это время "
        "не услышано. Продолжи одной-двумя короткими фразами: повтори главное из этой реплики; "
        "если ждал ответа, попроси его повторить; если прощался, спроси, нужно ли что-то ещё. "
        "Не переспрашивай о том, что уже согласовано. Если есть новое, ещё не выполненное "
        "указание оператора, сначала выполни его. Не здоровайся заново и не упоминай паузу.]"
    ),
}


PRICE_PERMISSION = {
    "en": ". If you are allowed to book or buy, you may agree to any price up to it yourself",
    "ru": ". Если тебе разрешено записывать или покупать, на любую цену до него включительно "
    "можешь согласиться сам",
}

# The app compares this amount with the scenario after the call.
AGREED_PRICE = {
    "en": 'As soon as we agree to a price, order or book something at a price, add "agreed_price" '
    'to "result": the full amount with all extra charges, digits only. Leave it out if we '
    "agreed to no price.",
    "ru": "Как только мы согласились на цену, заказали или записались по цене, добавь в "
    '"result" поле "agreed_price": полную сумму со всеми доплатами, только цифры. Если мы ни на '
    "какую цену не соглашались, не добавляй его.",
}
PriceChoice = Literal["pass_on", "accept"]


# In Russian, Ukrainian and Spanish the speaker's gender shows in the words.
OWN_GENDER = {
    "en": {
        "female": "Your voice is female: use feminine forms when you speak about yourself.",
        "male": "Your voice is male: use masculine forms when you speak about yourself.",
    },
    "ru": {
        "female": "У тебя женский голос: говори о себе в женском роде («я поняла», «я записала»).",
        "male": "У тебя мужской голос: говори о себе в мужском роде («я понял», «я записал»).",
    },
}


class Prompts(BaseModel):
    model_config = ConfigDict(
        extra="forbid", frozen=True, str_min_length=1, str_max_length=MAX_TEXT
    )
    initial_language: Literal["ru", "en", "es", "uk"] | None = None
    # The language of the instructions themselves; it follows the interface.
    text_language: Literal["en", "ru"] | None = None
    base: str
    greetings: dict[str, str]
    farewells: dict[str, str]
    scenario: str
    turn: str
    ivr: str = Field(default=ENGLISH["ivr"])
    hold: str = Field(default=ENGLISH["hold"])
    outcome: str = Field(default=ENGLISH["outcome"])
    survey: str = Field(default=ENGLISH["survey"])
    survey_rate: str = Field(default=ENGLISH["survey_rate"])
    alert: str = Field(default=ENGLISH["alert"])
    # Reactions to common situations: transfers, menus, refusals, closed offices.
    rules: Rules = Field(default_factory=lambda: shipped_rules(None))
    language: str
    coach: str
    translate: str = Field(default=ENGLISH["translate"])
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
        if '"alert"' not in self.alert:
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

    def report(
        self, fields: dict[str, str], survey: str = "decline", price: PriceChoice | None = None
    ) -> str:
        """How the model reports the outcome, answers a rating request and handles situations."""
        values = {"fields": ", ".join(f'"{name}" ({kind})' for name, kind in fields.items())}
        rating = self.survey_rate if survey == "rate" else self.survey
        code = self.text_language or "en"
        parts, texts = [self.render(values, self.outcome)], None
        if price is not None:
            parts.append(AGREED_PRICE[code])
            texts = {"price_limit": PRICE_RULES[price][code]}
        return "\n".join([*parts, rating, self.alert, self.rules.render(texts)])

    def named(self, language: str) -> str:
        """A language name in the language of the instructions."""
        if self.text_language == "ru":
            return LANGUAGE_NAMES_RU.get(language, language)
        return language

    def today(self, now: datetime) -> str:
        """Today's date, needed for "tomorrow" and "on Monday"."""
        if self.text_language == "ru":
            return f"Сегодня {WEEKDAYS_RU[now.weekday()]}, {now:%Y-%m-%d}, у нас {now:%H:%M}."
        return f"Today is {now:%A, %Y-%m-%d}, {now:%H:%M} on our side."

    def price_limit(self, price: str, choice: PriceChoice | None) -> str:
        """The limit, with the permission to agree to a price only where the scenario gives it."""
        return price + PRICE_PERMISSION[self.text_language or "en"] if choice == "accept" else price

    @property
    def pending_opening(self) -> str:
        return PENDING_OPENING[self.text_language or "en"]

    @property
    def after_pause(self) -> str:
        return AFTER_PAUSE[self.text_language or "en"]

    def compose(self, system: str, language: str, gender: Gender | None = None) -> str:
        parts = [system, self.turn, self.hold]
        if gender is not None and language != "English":
            parts.append(OWN_GENDER[self.text_language or "en"][gender])
        parts.append(self.language.replace("{language}", self.named(language)))
        return "\n".join(parts)


def shipped(language: str | None = None) -> Prompts:
    """The texts that come with this release."""
    texts = {**SHIPPED[language or "en"], "text_language": language}
    return Prompts.model_validate({**texts, "rules": shipped_rules(language)})


DEFAULTS = shipped()


def load_prompts(db, account_id: str) -> Prompts:
    if db is None:
        return DEFAULTS
    row = db.connection.execute(
        "SELECT settings, rules FROM assistant_preferences WHERE account_id=?", (account_id,)
    ).fetchone()
    if row is None:
        return DEFAULTS
    return restore(json.loads(row["settings"]), json.loads(row["rules"] or "null"))


def store_prompts(connection, account_id: str, prompts: Prompts) -> None:
    connection.execute(
        "INSERT OR REPLACE INTO assistant_preferences (account_id, settings, rules) "
        "VALUES (?, ?, ?)",
        (
            account_id,
            json.dumps(own_texts(prompts.model_dump(exclude={"rules"})), ensure_ascii=False),
            # Never null: that marks settings from before the rules.
            json.dumps(own_rules(prompts.rules) or {}, ensure_ascii=False),
        ),
    )


def restore(saved: dict, rules: dict | None = None) -> Prompts:
    """The user's own texts over the shipped ones in the chosen language.

    Without `rules` the settings come from 0.0.7 or earlier.
    """
    language = saved.get("text_language")
    texts = shipped(language).model_dump(exclude={"rules"})
    own = own_texts(saved)
    if rules is None:
        texts["rules"] = earlier_rules(own, language)
    else:
        texts["rules"] = restore_rules(rules, language)
    own.pop("playbook", None)
    for key, value in own.items():
        texts[key] = {**texts[key], **value} if isinstance(value, dict) else value
    return Prompts.model_validate(texts, context=STORED)


def own_texts(settings: dict) -> dict:
    """What the user chose or wrote, without copies of shipped texts.

    Everything else follows the interface language and improves with new releases.
    """
    own = {}
    for key, value in settings.items():
        if isinstance(value, dict):
            changed = {
                code: text for code, text in value.items() if not _is_shipped(key, text, code)
            }
            if changed:
                own[key] = changed
        elif value is not None and not _is_shipped(key, value):
            own[key] = value
    return own


def _is_shipped(key: str, text: str, code: str | None = None) -> bool:
    for texts in SHIPPED.values():
        value = texts.get(key)
        if text == (value.get(code) if isinstance(value, dict) else value):
            return True
    return hashlib.sha256(text.encode()).hexdigest()[:16] in RETIRED
