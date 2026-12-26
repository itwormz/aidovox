from __future__ import annotations

import re
from datetime import datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import yaml
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

DisclosureMode = Literal["allowed", "requires_approval", "forbidden"]
JsonScalar = str | int | float | bool | None
PLACEHOLDER = re.compile(r"^<[^>]+>$")
BCP47 = re.compile(r"^[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*$")
E164 = re.compile(r"^\+[1-9][0-9]{7,14}$")
ISO_DURATION = TypeAdapter(timedelta)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ValidationIssue(StrictModel):
    code: str
    path: str
    message: str


class Metadata(StrictModel):
    title: str = Field(min_length=1, max_length=200)
    created_by: str
    tags: list[str] = Field(default_factory=list)


class Target(StrictModel):
    organization: str = Field(min_length=1)
    contact_name: str | None = None
    phone_number: str
    recipient_policy: Literal["assume_dialed_target"]


class AllowedWindow(StrictModel):
    days: list[Literal["mon", "tue", "wed", "thu", "fri", "sat", "sun"]]
    start_local: str
    end_local: str


class Schedule(StrictModel):
    timezone: str
    not_before: str | None
    expires_at: str
    allowed_window: AllowedWindow
    when_missed: Literal["next_allowed_window", "require_approval", "cancel"]


class Caller(StrictModel):
    person_profile_id: str
    role: Literal["caller"]


class RepresentationAuthority(StrictModel):
    basis: Literal["direct_request", "legal_authority", "other"] | None
    scope: str | None
    confirmed_by_user: bool


class RepresentedParty(StrictModel):
    person_profile_id: str | None
    relationship_to_caller: str | None
    authority: RepresentationAuthority


class Participants(StrictModel):
    caller: Caller
    represented_party: RepresentedParty


class DisclosureStatement(StrictModel):
    mode: Literal["not_applicable", "at_start", "on_request", "custom"]
    text: str | None


class AiDisclosure(StrictModel):
    mode: Literal["announce_at_start", "on_request", "custom", "none"]
    text: str | None


class TargetRelationship(StrictModel):
    participant: Literal["caller", "represented_party"]
    value: str


class Identity(StrictModel):
    presentation: Literal["caller_as_self", "caller_for_represented_party"]
    representation_disclosure: DisclosureStatement
    target_relationship: TargetRelationship
    ai_disclosure: AiDisclosure


class Objective(StrictModel):
    primary: str = Field(min_length=1)
    success_criteria: list[str] = Field(min_length=1)
    acceptable_outcomes: list[str] = Field(min_length=1)


class Context(StrictModel):
    private_notes: str = Field(default="", max_length=4000)
    shareable_notes: str = Field(default="", max_length=4000)
    facts: dict[str, JsonScalar]
    assumptions: list[str]
    unknowns: list[str]


class DisclosureEntry(StrictModel):
    ref: str
    mode: DisclosureMode


class Disclosure(StrictModel):
    groups: list[DisclosureEntry]
    fields: list[DisclosureEntry]


class VerificationField(StrictModel):
    ref: str
    method: Literal["read_back_and_confirm"]


class Verification(StrictModel):
    fields: list[VerificationField]


class Money(StrictModel):
    currency: str
    amount: Decimal | str


class Authority(StrictModel):
    allowed_actions: list[str]
    requires_approval: list[str]
    forbidden_actions: list[str]
    monetary_limit: Money
    # The assistant may agree to a price up to the limit; otherwise it passes offers on.
    accept_within_limit: bool = False


class Language(StrictModel):
    primary_locale: str
    when_other_language: Literal["ask_and_switch", "stay_on_primary", "end_call", "manual"]
    allowed_fallback_locales: list[str]
    require_ready_voice_reference: bool


class OffTopic(StrictModel):
    redirect_attempts: int = Field(ge=0, le=20)
    after_limit: Literal["return_to_goal_or_end", "request_human", "end_call"]


class Ivr(StrictModel):
    preferred_departments: list[str]
    max_navigation_attempts: int = Field(ge=0, le=20)


class Hold(StrictModel):
    max_hold_seconds: int = Field(ge=0)
    announce_to_human_after_seconds: int = Field(ge=0)


class Voicemail(StrictModel):
    mode: Literal["disabled"]


class Survey(StrictModel):
    # A rating request after the conversation ("rate us from 1 to 5").
    mode: Literal["decline", "rate"] = "decline"


class Retry(StrictModel):
    enabled: bool
    retry_on: list[str]
    max_additional_attempts: int = Field(ge=0, le=20)
    interval_seconds: int = Field(ge=1)
    authorization: Literal["preapproved_in_task", "before_each_attempt"]
    respect_schedule_window: bool


class ExceptionTemplates(StrictModel):
    external_agent_unavailable: str
    protected_data_request: str
    emergency_end: str


class Conversation(StrictModel):
    language: Language
    opening: str
    strategy: list[str]
    off_topic: OffTopic
    required_questions: list[str]
    ivr: Ivr
    hold: Hold
    voicemail: Voicemail
    survey: Survey = Field(default_factory=Survey)
    retry: Retry
    exception_templates: ExceptionTemplates


class EphemeralInput(StrictModel):
    allow_one_time_code: bool
    ttl_seconds: int = Field(ge=1, le=3600)
    single_use: bool
    persist: Literal[False]


class HumanControl(StrictModel):
    supervision: Literal["live", "result_only"]
    allow_text_coaching: bool
    allow_voice_takeover: Literal[False]
    approval_timeout_seconds: int = Field(ge=1)
    ephemeral_input: EphemeralInput
    intervene_when: list[str]


class Safety(StrictModel):
    max_call_duration_seconds: int = Field(ge=1)
    max_call_cost: Money
    max_task_total_cost: Money
    hangup_when: list[str] = Field(min_length=1)


class FollowupChannel(StrictModel):
    type: Literal["email"]
    recipient_ref: str
    verify_recipient: Literal["read_back_and_confirm"]


class WrittenFollowup(StrictModel):
    mode: Literal["disabled", "preferred", "required"]
    channels: list[FollowupChannel]
    request: list[str]
    capture_promised_timeframe: bool


class RetentionArtifact(StrictModel):
    capture: bool | None = None
    content: Literal["metadata_only", "redacted", "full"] | None = None
    policy: Literal["discard_after_call", "duration", "until_deleted"]
    ttl: str | None
    consent_policy: str | None = None


class ExplicitRetention(StrictModel):
    audio: RetentionArtifact
    transcript: RetentionArtifact
    result: RetentionArtifact
    audit_log: RetentionArtifact


class Retention(StrictModel):
    mode: Literal["inherit", "explicit"]
    explicit: ExplicitRetention | None


class ExternalAgent(StrictModel):
    turn_timeout_seconds: int = Field(ge=1)
    lease_timeout_seconds: int = Field(ge=1)
    on_disconnect: Literal["play_template_and_hangup"]


class Runtime(StrictModel):
    telephony_profile: str
    stt_profile: str
    tts_profile: str
    voice_profile: str
    dialogue_driver: Literal["builtin_llm", "external_agent", "none"]
    model_profile: str
    external_agent: ExternalAgent


class Output(StrictModel):
    summary_language: str
    fields: dict[str, str]


class TaskDocument(StrictModel):
    version: Literal[6]
    metadata: Metadata
    target: Target
    schedule: Schedule
    participants: Participants
    identity: Identity
    objective: Objective
    context: Context
    disclosure: Disclosure
    verification: Verification
    authority: Authority
    conversation: Conversation
    human_control: HumanControl
    safety: Safety
    written_followup: WrittenFollowup
    retention: Retention
    runtime: Runtime
    output: Output

    @classmethod
    def from_yaml(cls, path: Path) -> TaskDocument:
        with path.open(encoding="utf-8") as stream:
            document = yaml.safe_load(stream)
        return cls.model_validate(document)

    def semantic_issues(self, *, for_execution: bool) -> tuple[ValidationIssue, ...]:
        issues: list[ValidationIssue] = []
        self._validate_target(issues)
        self._validate_schedule(issues)
        self._validate_participants(issues)
        self._validate_disclosure(issues)
        self._validate_authority(issues)
        self._validate_conversation(issues)
        self._validate_written_followup(issues)
        self._validate_retention(issues)
        self._validate_output(issues)
        self._validate_runtime(issues, for_execution=for_execution)
        if for_execution:
            self._validate_placeholders(issues)
        return tuple(issues)

    def _validate_target(self, issues: list[ValidationIssue]) -> None:
        if not E164.fullmatch(self.target.phone_number):
            _issue(issues, "invalid_e164", "target.phone_number", "Use an E.164 number")

    def _validate_schedule(self, issues: list[ValidationIssue]) -> None:
        try:
            ZoneInfo(self.schedule.timezone)
        except (ZoneInfoNotFoundError, ValueError):
            _issue(issues, "invalid_timezone", "schedule.timezone", "Use an IANA timezone")
        for name, raw in (
            ("start_local", self.schedule.allowed_window.start_local),
            ("end_local", self.schedule.allowed_window.end_local),
        ):
            try:
                if time.fromisoformat(raw).tzinfo is not None:
                    raise ValueError("Local windows use the schedule timezone")
            except ValueError:
                _issue(
                    issues,
                    "invalid_local_time",
                    f"schedule.allowed_window.{name}",
                    "Use an ISO local time",
                )
        for name, raw in (
            ("not_before", self.schedule.not_before),
            ("expires_at", self.schedule.expires_at),
        ):
            if raw is None:
                continue
            try:
                if datetime.fromisoformat(raw).tzinfo is None:
                    _issue(
                        issues,
                        "timestamp_timezone_required",
                        f"schedule.{name}",
                        "Include a timezone offset",
                    )
            except ValueError:
                _issue(
                    issues,
                    "invalid_timestamp",
                    f"schedule.{name}",
                    "Use an ISO 8601 timestamp",
                )
        if not self.schedule.allowed_window.days:
            _issue(
                issues,
                "empty_allowed_window",
                "schedule.allowed_window.days",
                "Choose at least one day",
            )

    def _validate_participants(self, issues: list[ValidationIssue]) -> None:
        represented = self.participants.represented_party
        acting_for_other = self.identity.presentation == "caller_for_represented_party"
        if acting_for_other:
            required = {
                "person_profile_id": represented.person_profile_id,
                "relationship_to_caller": represented.relationship_to_caller,
                "authority.basis": represented.authority.basis,
                "authority.scope": represented.authority.scope,
            }
            for path, value in required.items():
                if not value:
                    _issue(
                        issues,
                        "representation_incomplete",
                        f"participants.represented_party.{path}",
                        "Required when acting for another person",
                    )
            if not represented.authority.confirmed_by_user:
                _issue(
                    issues,
                    "authority_unconfirmed",
                    "participants.represented_party.authority.confirmed_by_user",
                    "The user must confirm authority for this task",
                )
            if self.identity.representation_disclosure.mode == "not_applicable":
                _issue(
                    issues,
                    "representation_disclosure_missing",
                    "identity.representation_disclosure.mode",
                    "Choose when representation is disclosed",
                )
        elif represented.person_profile_id is not None:
            _issue(
                issues,
                "unexpected_represented_party",
                "participants.represented_party.person_profile_id",
                "Remove represented party or change presentation mode",
            )
        if (
            self.identity.representation_disclosure.mode == "custom"
            and not self.identity.representation_disclosure.text
        ):
            _issue(
                issues,
                "custom_text_missing",
                "identity.representation_disclosure.text",
                "Custom disclosure text is required",
            )
        if self.identity.ai_disclosure.mode == "custom" and not self.identity.ai_disclosure.text:
            _issue(
                issues,
                "custom_text_missing",
                "identity.ai_disclosure.text",
                "Custom AI disclosure text is required",
            )

    def _validate_disclosure(self, issues: list[ValidationIssue]) -> None:
        for section, entries in (
            ("groups", self.disclosure.groups),
            ("fields", self.disclosure.fields),
        ):
            seen: set[str] = set()
            for index, entry in enumerate(entries):
                if entry.ref in seen:
                    _issue(
                        issues,
                        "duplicate_disclosure_ref",
                        f"disclosure.{section}.{index}.ref",
                        "A disclosure reference may appear only once per section",
                    )
                seen.add(entry.ref)

    def _validate_authority(self, issues: list[ValidationIssue]) -> None:
        action_sets = {
            "allowed_actions": set(self.authority.allowed_actions),
            "requires_approval": set(self.authority.requires_approval),
            "forbidden_actions": set(self.authority.forbidden_actions),
        }
        names = list(action_sets)
        for index, left in enumerate(names):
            for right in names[index + 1 :]:
                overlap = action_sets[left] & action_sets[right]
                if overlap:
                    _issue(
                        issues,
                        "action_policy_overlap",
                        "authority",
                        f"Actions appear in both {left} and {right}: {', '.join(sorted(overlap))}",
                    )
        for path, money in (
            ("authority.monetary_limit", self.authority.monetary_limit),
            ("safety.max_call_cost", self.safety.max_call_cost),
            ("safety.max_task_total_cost", self.safety.max_task_total_cost),
        ):
            if decimal_amount(money.amount) is None:
                _issue(issues, "invalid_money", f"{path}.amount", "Use a non-negative amount")

        authority = self.authority
        if authority.accept_within_limit and decimal_amount(authority.monetary_limit.amount) == 0:
            _issue(
                issues,
                "accept_without_limit",
                "authority.monetary_limit.amount",
                "Set the highest price the assistant may agree to",
            )

        call_cost = decimal_amount(self.safety.max_call_cost.amount)
        task_cost = decimal_amount(self.safety.max_task_total_cost.amount)
        if (
            call_cost is not None
            and task_cost is not None
            and self.safety.max_call_cost.currency == self.safety.max_task_total_cost.currency
            and task_cost < call_cost
        ):
            _issue(
                issues,
                "task_cost_below_call_cost",
                "safety.max_task_total_cost.amount",
                "Task total cost cannot be below per-call cost",
            )

    def _validate_conversation(self, issues: list[ValidationIssue]) -> None:
        locales = {
            "conversation.language.primary_locale": self.conversation.language.primary_locale,
            "output.summary_language": self.output.summary_language,
            **{
                f"conversation.language.allowed_fallback_locales.{index}": locale
                for index, locale in enumerate(self.conversation.language.allowed_fallback_locales)
            },
        }
        for path, locale in locales.items():
            if not BCP47.fullmatch(locale):
                _issue(
                    issues,
                    "invalid_locale",
                    path,
                    "Use a BCP 47 locale",
                )
        if (
            self.conversation.hold.announce_to_human_after_seconds
            > self.conversation.hold.max_hold_seconds
        ):
            _issue(
                issues,
                "hold_notice_after_limit",
                "conversation.hold.announce_to_human_after_seconds",
                "Human notice must happen before the hold limit",
            )
        retry = self.conversation.retry
        if retry.enabled:
            if not retry.retry_on or any(not reason.strip() for reason in retry.retry_on):
                _issue(
                    issues,
                    "retry_conditions_required",
                    "conversation.retry.retry_on",
                    "Specify retry conditions",
                )
            if retry.max_additional_attempts < 1:
                _issue(
                    issues,
                    "retry_attempts_required",
                    "conversation.retry.max_additional_attempts",
                    "Enabled retries require at least one attempt",
                )
        if not self.human_control.ephemeral_input.single_use:
            _issue(
                issues,
                "ephemeral_single_use_required",
                "human_control.ephemeral_input.single_use",
                "One-time codes must be single use",
            )
        for name, template in self.conversation.exception_templates:
            if not template.strip():
                _issue(
                    issues,
                    "exception_template_required",
                    f"conversation.exception_templates.{name}",
                    "Choose an exception template",
                )

    def _validate_written_followup(self, issues: list[ValidationIssue]) -> None:
        followup = self.written_followup
        if followup.mode == "disabled":
            return
        if not followup.channels:
            _issue(
                issues,
                "followup_recipient_required",
                "written_followup.channels",
                "Choose at least one follow-up recipient",
            )
        seen: set[str] = set()
        for index, channel in enumerate(followup.channels):
            if channel.recipient_ref in seen:
                _issue(
                    issues,
                    "duplicate_followup_recipient_ref",
                    f"written_followup.channels.{index}.recipient_ref",
                    "A follow-up recipient may appear only once",
                )
            seen.add(channel.recipient_ref)
        if not any(item.strip() for item in followup.request):
            _issue(
                issues,
                "followup_request_required",
                "written_followup.request",
                "Describe the requested written content",
            )

    def _validate_retention(self, issues: list[ValidationIssue]) -> None:
        if self.retention.mode == "explicit" and self.retention.explicit is None:
            _issue(
                issues,
                "explicit_retention_missing",
                "retention.explicit",
                "Explicit retention requires all artifact policies",
            )
        if self.retention.mode == "inherit" and self.retention.explicit is not None:
            _issue(
                issues,
                "unexpected_explicit_retention",
                "retention.explicit",
                "Remove explicit policies or select explicit mode",
            )
        if self.retention.explicit:
            for name, artifact in self.retention.explicit:
                if artifact.policy == "duration" and not artifact.ttl:
                    _issue(
                        issues,
                        "retention_ttl_missing",
                        f"retention.explicit.{name}.ttl",
                        "Duration retention requires a TTL",
                    )
                elif artifact.policy == "duration":
                    try:
                        duration = ISO_DURATION.validate_python(artifact.ttl)
                    except ValidationError:
                        duration = None
                    if duration is None or not artifact.ttl.startswith(("P", "-P")):
                        _issue(
                            issues,
                            "invalid_retention_ttl",
                            f"retention.explicit.{name}.ttl",
                            "Use an ISO 8601 duration",
                        )
                    elif duration <= timedelta(0):
                        _issue(
                            issues,
                            "retention_ttl_not_positive",
                            f"retention.explicit.{name}.ttl",
                            "Retention TTL must be positive",
                        )
                if artifact.policy != "duration" and artifact.ttl:
                    _issue(
                        issues,
                        "unexpected_retention_ttl",
                        f"retention.explicit.{name}.ttl",
                        "TTL is valid only for duration retention",
                    )
            audio = self.retention.explicit.audio
            if audio.capture is None:
                _issue(
                    issues,
                    "audio_capture_required",
                    "retention.explicit.audio.capture",
                    "Choose whether audio is captured",
                )
            if audio.capture and not (audio.consent_policy and audio.consent_policy.strip()):
                _issue(
                    issues,
                    "audio_consent_required",
                    "retention.explicit.audio.consent_policy",
                    "Audio capture requires an explicit consent policy",
                )
            for name, allowed in (
                ("transcript", {"redacted", "full"}),
                ("audit_log", {"metadata_only", "redacted", "full"}),
            ):
                if getattr(self.retention.explicit, name).content not in allowed:
                    _issue(
                        issues,
                        "invalid_retention_content",
                        f"retention.explicit.{name}.content",
                        f"Choose a supported {name} content level",
                    )

    def _validate_output(self, issues: list[ValidationIssue]) -> None:
        for name, field_type in self.output.fields.items():
            if not name.strip():
                _issue(
                    issues,
                    "output_field_name_required",
                    "output.fields",
                    "Output field name is required",
                )
            if not field_type.strip():
                _issue(
                    issues,
                    "output_field_type_required",
                    f"output.fields.{name}" if name else "output.fields",
                    "Output field type is required",
                )

    def _validate_runtime(self, issues: list[ValidationIssue], *, for_execution: bool) -> None:
        if for_execution and self.runtime.dialogue_driver == "none":
            _issue(
                issues,
                "dialogue_driver_required",
                "runtime.dialogue_driver",
                "Diagnostics-only tasks cannot start a conversation",
            )
        if (
            self.runtime.external_agent.lease_timeout_seconds
            < self.runtime.external_agent.turn_timeout_seconds
        ):
            _issue(
                issues,
                "lease_shorter_than_turn",
                "runtime.external_agent.lease_timeout_seconds",
                "Lease timeout must cover the turn timeout",
            )

    def _validate_placeholders(self, issues: list[ValidationIssue]) -> None:
        def visit(value: object, path: str) -> None:
            if isinstance(value, str) and PLACEHOLDER.fullmatch(value):
                _issue(issues, "placeholder", path, "Replace the template placeholder")
            elif isinstance(value, dict):
                for key, nested in value.items():
                    visit(nested, f"{path}.{key}" if path else str(key))
            elif isinstance(value, list):
                for index, nested in enumerate(value):
                    visit(nested, f"{path}.{index}")

        visit(self.model_dump(mode="json"), "")


def _issue(issues: list[ValidationIssue], code: str, path: str, message: str) -> None:
    issues.append(ValidationIssue(code=code, path=path, message=message))


def decimal_amount(value: Decimal | str) -> Decimal | None:
    try:
        amount = Decimal(value)
    except (InvalidOperation, ValueError):
        return None
    return amount if amount.is_finite() and amount >= 0 else None
