"""Ready-made call cases: the questions a wizard asks and how answers shape a draft.

The catalog lives in ``cases.yaml``. Applying a case never grants more than the answers
say: facts the user enters for the call become shareable facts, private answers stay in
private notes, and authority comes only from the case and the chosen options.
"""

from __future__ import annotations

import copy
import re
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from aidovox.tasks.brief import deep_merge

LOCALES = ("ru", "en")
PLACEHOLDER = re.compile(r"\{([a-z_]+)\}")
PHONE = re.compile(r"\+[1-9]\d{6,14}")
KEY = re.compile(r"[a-z][a-z0-9_]{0,39}")
MAX_TEXT = 500
MAX_LINES = 10


class Text(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    ru: str = Field(min_length=1)
    en: str = Field(min_length=1)

    def get(self, locale: str) -> str:
        return getattr(self, locale)


class Patch(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    set: dict[str, Any] = Field(default_factory=dict)
    add: dict[str, list[Any]] = Field(default_factory=dict)


class Option(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    value: str = Field(pattern=KEY.pattern)
    label: Text
    ru: Patch = Field(default_factory=Patch)
    en: Patch = Field(default_factory=Patch)


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    key: str = Field(pattern=KEY.pattern)
    ask: Text
    hint: Text | None = None
    kind: Literal["text", "lines", "phone", "choice"] = "text"
    required: bool = False
    required_when: dict[str, str] = Field(default_factory=dict)
    path: str | None = None
    fact: bool = False
    private: bool = False
    options: tuple[Option, ...] = ()

    @model_validator(mode="after")
    def one_destination(self):
        if sum((self.path is not None, self.fact, self.private)) > 1:
            raise ValueError(f"{self.key}: choose one of path, fact or private")
        if (self.kind == "choice") != bool(self.options):
            raise ValueError(f"{self.key}: choice questions and only they have options")
        return self

    def view(self, locale: str) -> dict[str, Any]:
        """What the wizard shows for this question in ``locale``."""
        view: dict[str, Any] = {
            "key": self.key,
            "ask": self.ask.get(locale),
            "kind": self.kind,
            "required": self.required,
            "shared": self.fact,
            "private": self.private,
        }
        if self.required_when:
            view["required_when"] = dict(self.required_when)
        if self.hint:
            view["hint"] = self.hint.get(locale)
        if self.options:
            view["options"] = [
                {"value": option.value, "label": option.label.get(locale)}
                for option in self.options
            ]
        return view


class Case(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    id: str = Field(pattern=KEY.pattern)
    icon: str
    title: Text
    summary: Text
    questions: tuple[Question, ...]
    document: dict[str, dict[str, Any]]

    @model_validator(mode="after")
    def complete(self):
        if set(self.document) != set(LOCALES):
            raise ValueError(f"{self.id}: provide a document patch per locale")
        return self

    def view(self, locale: str, common: tuple[Question, ...]) -> dict[str, Any]:
        """The case card and its questions, ``common`` first, in ``locale``."""
        return {
            "id": self.id,
            "icon": self.icon,
            "title": self.title.get(locale),
            "summary": self.summary.get(locale),
            "questions": [question.view(locale) for question in (*common, *self.questions)],
        }

    def patch(self, locale: str, answers: dict[str, Any]) -> Any:
        """The document patch for ``locale`` with the answers filled in."""
        return _render(self.document[locale], answers)


class CaseError(ValueError):
    """Answers that cannot shape a draft; ``fields`` maps question keys to problems."""

    def __init__(self, fields: dict[str, str]):
        super().__init__("invalid_case_answers")
        self.fields = fields


class Catalog(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    common: tuple[Question, ...]
    cases: tuple[Case, ...]

    @model_validator(mode="after")
    def unique(self):
        ids = [case.id for case in self.cases]
        if len(ids) != len(set(ids)):
            raise ValueError("Case ids must be unique")
        for case in self.cases:
            keys = [question.key for question in (*self.common, *case.questions)]
            if len(keys) != len(set(keys)):
                raise ValueError(f"{case.id}: question keys must be unique")
            known = set(keys)
            for question in case.questions:
                if not set(question.required_when) <= known:
                    raise ValueError(f"{case.id}: {question.key} depends on an unknown key")
            for text in _strings(
                [case.document, *(o.model_dump() for q in case.questions for o in q.options)]
            ):
                unknown = set(PLACEHOLDER.findall(text)) - known
                if unknown:
                    raise ValueError(f"{case.id}: unknown placeholders {sorted(unknown)}")
        return self


def _strings(value: Any):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _strings(item)


CATALOG = Catalog.model_validate(
    yaml.safe_load(Path(__file__).with_name("cases.yaml").read_text(encoding="utf-8"))
)


def pick_locale(locale: str | None) -> str:
    return "ru" if (locale or "").lower().startswith("ru") else "en"


def get_case(case_id: str) -> Case:
    for case in CATALOG.cases:
        if case.id == case_id:
            return case
    raise KeyError(case_id)


def case_view(case: Case, locale: str | None) -> dict[str, Any]:
    return case.view(pick_locale(locale), CATALOG.common)


def list_cases(locale: str | None) -> list[dict[str, Any]]:
    return [case_view(case, locale) for case in CATALOG.cases]


def _clean(question: Question, value: Any) -> str | list[str] | None:
    """Normalise one answer; ``None`` means unanswered."""
    if value is None:
        return None
    if question.kind == "lines":
        items = value.splitlines() if isinstance(value, str) else value
        if not isinstance(items, list) or not all(isinstance(item, str) for item in items):
            raise ValueError("lines_expected")
        cleaned = [item.strip() for item in items if item.strip()]
        if len(cleaned) > MAX_LINES or any(len(item) > MAX_TEXT for item in cleaned):
            raise ValueError("too_long")
        return cleaned or None
    if not isinstance(value, str):
        raise ValueError("text_expected")
    text = value.strip()
    if not text:
        return None
    if len(text) > MAX_TEXT:
        raise ValueError("too_long")
    if question.kind == "phone":
        text = re.sub(r"[\s()-]", "", text)
        if not PHONE.fullmatch(text):
            raise ValueError("invalid_phone")
    if question.kind == "choice" and text not in {option.value for option in question.options}:
        raise ValueError("invalid_choice")
    return text


def validate_answers(case: Case, answers: dict[str, Any]) -> dict[str, str | list[str]]:
    questions = (*CATALOG.common, *case.questions)
    known = {question.key for question in questions}
    problems = {key: "unknown_question" for key in answers if key not in known}
    clean: dict[str, str | list[str]] = {}
    for question in questions:
        try:
            value = _clean(question, answers.get(question.key))
        except ValueError as error:
            problems[question.key] = str(error)
            continue
        if value is not None:
            clean[question.key] = value
    for question in questions:
        needed = question.required or any(
            clean.get(key) == value for key, value in question.required_when.items()
        )
        if needed and question.key not in clean and question.key not in problems:
            problems[question.key] = "required"
    if problems:
        raise CaseError(problems)
    return clean


def _render(value: Any, answers: dict[str, str | list[str]]) -> Any:
    """Fill placeholders; list items with an unanswered placeholder are left out."""

    def text(item: str) -> str | None:
        keys = PLACEHOLDER.findall(item)
        if any(key not in answers for key in keys):
            return None
        return PLACEHOLDER.sub(
            lambda match: (
                "; ".join(answers[match[1]])
                if isinstance(answers[match[1]], list)
                else answers[match[1]]
            ),
            item,
        )

    if isinstance(value, str):
        rendered = text(value)
        # Scalar strings only use required answers; strip a dangling placeholder otherwise.
        return rendered if rendered is not None else PLACEHOLDER.sub("", value).strip(" :·")
    if isinstance(value, dict):
        if set(value) == {"if", "item"}:
            return value["item"] if value["if"] in answers else None
        return {key: _render(item, answers) for key, item in value.items()}
    if isinstance(value, list):
        items: list[Any] = []
        for item in value:
            whole = PLACEHOLDER.fullmatch(item) if isinstance(item, str) else None
            if whole and isinstance(answers.get(whole[1]), list):
                items.extend(answers[whole[1]])
            elif isinstance(item, str):
                rendered = text(item)
                if rendered is not None:
                    items.append(rendered)
            else:
                rendered = _render(item, answers)
                if rendered is not None:
                    items.append(rendered)
        return items
    return copy.deepcopy(value)


def _container(document: dict, path: str) -> tuple[dict, str]:
    *parents, last = path.split(".")
    node = document
    for key in parents:
        node = node.setdefault(key, {})
    return node, last


def apply_case(
    document: dict, case_id: str, answers: dict[str, Any], locale: str | None
) -> dict[str, Any]:
    """Return ``document`` shaped by the case and the user's answers.

    Raises ``KeyError`` for an unknown case and ``CaseError`` for invalid answers.
    """
    case = get_case(case_id)
    locale = pick_locale(locale)
    clean = validate_answers(case, answers)
    patch = case.patch(locale, clean)
    result = deep_merge(copy.deepcopy(document), patch)  # never change the caller's draft
    questions = (*CATALOG.common, *case.questions)
    for question in questions:
        value = clean.get(question.key)
        if question.kind == "choice" and value is not None:
            option = next(o for o in question.options if o.value == value)
            choice = getattr(option, locale)
            for path, item in _render(choice.set, clean).items():
                node, key = _container(result, path)
                node[key] = item
            for path, items in _render(choice.add, clean).items():
                node, key = _container(result, path)
                node[key] = [*node.get(key, []), *(i for i in items if i not in node.get(key, []))]
    context = result.setdefault("context", {})
    facts = context.setdefault("facts", {})
    disclosure = result.setdefault("disclosure", {}).setdefault("fields", [])
    private_lines = []
    for question in questions:
        value = clean.get(question.key)
        if value is None:
            continue
        text = "; ".join(value) if isinstance(value, list) else value
        if question.path:
            node, key = _container(result, question.path)
            node[key] = text
        elif question.fact:
            facts[question.key] = text
            ref = f"context.facts.{question.key}"
            disclosure[:] = [entry for entry in disclosure if entry.get("ref") != ref]
            # The wizard says these values are named when asked.
            disclosure.append({"ref": ref, "mode": "allowed"})
        elif question.private:
            private_lines.append(f"{question.ask.get(locale)}: {text}")
    if private_lines:
        notes = [context.get("private_notes") or "", *private_lines]
        context["private_notes"] = "\n".join(line for line in notes if line)
    tags = result.setdefault("metadata", {}).setdefault("tags", [])
    if f"case:{case.id}" not in tags:
        tags.append(f"case:{case.id}")
    return result
