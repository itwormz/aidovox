"""Builds the live-call dialogue prompt from a TaskDocument.

The runtime never invents its own goal: the system prompt is derived from the
task's objective, context, authority, disclosure and safety policy. This keeps a
real call aligned with the same document the dry-run uses.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal

from aidovox.identity.vault import IdentityVault, VaultError
from aidovox.tasks.policy import PolicySnapshot
from aidovox.tasks.schema import TaskDocument, decimal_amount

from .prompts import DEFAULTS, PriceChoice, Prompts

MIN_REDACTABLE = 4
HIDDEN = "[скрыто]"  # what a forbidden value is replaced with
# Digits, also in groups of three, with one or two decimals.
AMOUNT = re.compile(
    r"([0-9]{1,3}(?:[\s'’.,][0-9]{3})+(?![0-9])|[0-9]+)(?:[.,]([0-9]{1,2})(?![0-9]))?"
)


def forbidden_values(vault: IdentityVault, account_id: str, snapshot: PolicySnapshot) -> list[str]:
    """Resolve the concrete values the policy forbids the agent to disclose."""
    values: list[str] = []
    for disclosure in snapshot.disclosures:
        if disclosure.mode != "forbidden":
            continue
        if disclosure.source == "context":
            value = snapshot.context_value(disclosure.ref)
            if value is not None:
                values.append(value)
        elif disclosure.source == "field" and disclosure.field_id:
            try:
                values.append(vault.get_field(account_id, disclosure.field_id).value)
            except VaultError:
                continue
    return [value for value in values if len(value) >= MIN_REDACTABLE]


class DisclosureGuard:
    """Server-side redaction of forbidden values in the agent's spoken reply."""

    def __init__(self, values: list[str], placeholder: str = HIDDEN) -> None:
        self.values = sorted(set(values), key=len, reverse=True)
        self.placeholder = placeholder

    @property
    def active(self) -> bool:
        return bool(self.values)

    def apply(self, text: str) -> str:
        result = text
        for value in self.values:
            result = result.replace(value, self.placeholder)
        return result

    def undecided(self, text: str) -> bool:
        """True when the text may end in the middle of a forbidden value."""
        return any(
            text.endswith(value[:size]) for value in self.values for size in range(1, len(value))
        )


def price_choice(task: TaskDocument) -> PriceChoice | None:
    """What the scenario does with a price within its limit; ``None`` when it sets no limit."""
    if not decimal_amount(task.authority.monetary_limit.amount):
        return None
    return "accept" if task.authority.accept_within_limit else "pass_on"


def price_not_allowed(task: TaskDocument, agreed: object) -> bool:
    """Whether an agreed price is one the scenario does not let the assistant accept."""
    choice, amounts = price_choice(task), written_amounts(agreed)
    if choice is None:
        return False
    if HIDDEN in str(agreed):  # it matched a forbidden value: nobody can tell, so better look
        return True
    if not any(amounts):
        return False
    # Several numbers ("2 x 300") have no clear total, so the user should look.
    limit = decimal_amount(task.authority.monetary_limit.amount)
    return choice == "pass_on" or len(amounts) > 1 or limit is None or amounts[0] > limit


def written_amounts(value: object) -> list[Decimal]:
    """The numbers in what a model wrote: "550 EUR", "1 200,50", "1,200", "450 + 100"."""
    amounts = []
    for whole, rest in AMOUNT.findall("" if isinstance(value, bool) else str(value)):
        amounts.append(Decimal(f"{re.sub(r'[^0-9]', '', whole)}.{rest or 0}"))
    return amounts


def build_system_prompt(task: TaskDocument, prompts: Prompts = DEFAULTS) -> str:
    identity = task.identity
    limit = task.authority.monetary_limit
    price = f"{limit.amount} {limit.currency}" if decimal_amount(limit.amount) else None
    choice = price_choice(task)
    entries = [entry for entry in task.disclosure.fields if entry.mode == "allowed"]
    values = {
        "goal": task.objective.primary,
        "success": "; ".join(task.objective.success_criteria),
        "outcomes": "; ".join(task.objective.acceptable_outcomes),
        "strategy": "; ".join(task.conversation.strategy),
        "questions": "; ".join(task.conversation.required_questions),
        "facts": "; ".join(
            f"{key} = {value}"
            for key, value in task.context.facts.items()
            if any(e.ref == f"context.facts.{key}" for e in entries)
        ),
        "private": task.context.private_notes,
        "shareable": task.context.shareable_notes,
        "introduction": identity.ai_disclosure.text
        if identity.ai_disclosure.mode != "none"
        else None,
        "representation": identity.representation_disclosure.text
        if identity.representation_disclosure.mode != "not_applicable"
        else None,
        "allowed_fields": ", ".join(e.ref for e in entries),
        "actions": ", ".join(task.authority.allowed_actions),
        "approval": ", ".join(task.authority.requires_approval),
        "forbidden": ", ".join(task.authority.forbidden_actions),
        # New drafts start at zero: without a limit no price is "above" it.
        "limit": prompts.price_limit(price, choice) if price else None,
        "redirects": str(task.conversation.off_topic.redirect_attempts),
        "hangup": "; ".join(task.safety.hangup_when),
    }
    ivr = task.conversation.ivr
    keypad = prompts.keypad(ivr.max_navigation_attempts, ivr.preferred_departments)
    report = prompts.report(task.output.fields, task.conversation.survey.mode, choice)
    parts = (prompts.base, prompts.render(values), keypad, report)
    return "\n".join(part for part in parts if part)


@dataclass(frozen=True)
class TaskDialogue:
    """Dialogue inputs derived from a task document."""

    task: TaskDocument
    prompts: Prompts = DEFAULTS

    @property
    def greeting(self) -> str:
        code = self.task.conversation.language.primary_locale.split("-")[0].lower()
        return self.task.conversation.opening.strip() or self.prompts.greeting(code)

    @property
    def system_prompt(self) -> str:
        return build_system_prompt(self.task, self.prompts)

    @property
    def keypad_limit(self) -> int:
        return self.task.conversation.ivr.max_navigation_attempts
