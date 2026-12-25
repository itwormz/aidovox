"""Builds the live-call dialogue prompt from a TaskDocument.

The runtime never invents its own goal: the system prompt is derived from the
task's objective, context, authority, disclosure and safety policy. This keeps a
real call aligned with the same document the dry-run uses.
"""

from __future__ import annotations

from dataclasses import dataclass

from aidovox.identity.vault import IdentityVault, VaultError
from aidovox.tasks.policy import PolicySnapshot
from aidovox.tasks.schema import TaskDocument, decimal_amount

from .prompts import DEFAULTS, Prompts

MIN_REDACTABLE = 4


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

    def __init__(self, values: list[str], placeholder: str = "[скрыто]") -> None:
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


def build_system_prompt(task: TaskDocument, prompts: Prompts = DEFAULTS) -> str:
    identity = task.identity
    limit = task.authority.monetary_limit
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
        "limit": f"{limit.amount} {limit.currency}" if decimal_amount(limit.amount) else None,
        "redirects": str(task.conversation.off_topic.redirect_attempts),
        "hangup": "; ".join(task.safety.hangup_when),
    }
    ivr = task.conversation.ivr
    keypad = prompts.keypad(ivr.max_navigation_attempts, ivr.preferred_departments)
    report = prompts.report(task.output.fields, task.conversation.survey.mode)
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
