from copy import deepcopy
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from aidovox.tasks.schema import TaskDocument


def test_public_template_matches_version_six_typed_schema() -> None:
    task = TaskDocument.from_yaml(Path("templates/call-task.yaml"))

    assert task.version == 6
    draft_codes = {issue.code for issue in task.semantic_issues(for_execution=False)}
    execution_codes = {issue.code for issue in task.semantic_issues(for_execution=True)}
    assert "invalid_e164" in draft_codes
    assert "placeholder" not in draft_codes
    assert "placeholder" in execution_codes


def test_schema_rejects_unknown_fields() -> None:
    raw = yaml.safe_load(Path("templates/call-task.yaml").read_text())
    raw["unexpected"] = True

    with pytest.raises(ValidationError, match="unexpected"):
        TaskDocument.model_validate(raw)


def test_representation_requires_person_authority_and_disclosure() -> None:
    raw = yaml.safe_load(Path("templates/call-task.yaml").read_text())
    raw = deepcopy(raw)
    raw["identity"]["presentation"] = "caller_for_represented_party"

    issues = TaskDocument.model_validate(raw).semantic_issues(for_execution=False)
    codes = {issue.code for issue in issues}

    assert "representation_incomplete" in codes
    assert "authority_unconfirmed" in codes
    assert "representation_disclosure_missing" in codes


def test_enabled_written_followup_requires_channel_request_and_unique_recipients() -> None:
    raw = deepcopy(yaml.safe_load(Path("templates/call-task.yaml").read_text()))
    raw["written_followup"] = {
        "mode": "required",
        "channels": [
            {
                "type": "email",
                "recipient_ref": "context.facts.order_number",
                "verify_recipient": "read_back_and_confirm",
            },
            {
                "type": "email",
                "recipient_ref": "context.facts.order_number",
                "verify_recipient": "read_back_and_confirm",
            },
        ],
        "request": ["   "],
        "capture_promised_timeframe": True,
    }

    issues = TaskDocument.model_validate(raw).semantic_issues(for_execution=False)
    by_path = {issue.path: issue.code for issue in issues}

    assert by_path["written_followup.channels.1.recipient_ref"] == (
        "duplicate_followup_recipient_ref"
    )
    assert by_path["written_followup.request"] == "followup_request_required"

    raw["written_followup"].update(mode="disabled", request=[])
    disabled = TaskDocument.model_validate(raw).semantic_issues(for_execution=False)
    assert not any(issue.path.startswith("written_followup") for issue in disabled)


def test_enabled_written_followup_requires_at_least_one_channel() -> None:
    raw = deepcopy(yaml.safe_load(Path("templates/call-task.yaml").read_text()))
    raw["written_followup"].update(mode="preferred", channels=[], request=["Confirmation"])

    issues = TaskDocument.model_validate(raw).semantic_issues(for_execution=False)

    assert ("written_followup.channels", "followup_recipient_required") in {
        (issue.path, issue.code) for issue in issues
    }


@pytest.mark.parametrize(
    ("ttl", "expected_code"),
    [
        ("not-a-duration", "invalid_retention_ttl"),
        ("P0D", "retention_ttl_not_positive"),
        ("-P1D", "retention_ttl_not_positive"),
    ],
)
def test_duration_retention_requires_positive_iso8601_ttl(ttl: str, expected_code: str) -> None:
    raw = deepcopy(yaml.safe_load(Path("templates/call-task.yaml").read_text()))
    raw["retention"] = {
        "mode": "explicit",
        "explicit": {
            "audio": {
                "capture": False,
                "policy": "discard_after_call",
                "ttl": None,
                "consent_policy": None,
            },
            "transcript": {"content": "redacted", "policy": "duration", "ttl": ttl},
            "result": {"policy": "until_deleted", "ttl": None},
            "audit_log": {"content": "metadata_only", "policy": "duration", "ttl": "P30D"},
        },
    }

    issues = TaskDocument.model_validate(raw).semantic_issues(for_execution=False)

    assert ("retention.explicit.transcript.ttl", expected_code) in {
        (issue.path, issue.code) for issue in issues
    }


def test_audio_capture_requires_consent_and_output_fields_require_names_and_types() -> None:
    raw = deepcopy(yaml.safe_load(Path("templates/call-task.yaml").read_text()))
    raw["retention"] = {
        "mode": "explicit",
        "explicit": {
            "audio": {
                "capture": True,
                "policy": "until_deleted",
                "ttl": None,
                "consent_policy": "   ",
            },
            "transcript": {"content": "redacted", "policy": "duration", "ttl": "P7D"},
            "result": {"policy": "until_deleted", "ttl": None},
            "audit_log": {"content": "metadata_only", "policy": "duration", "ttl": "P30D"},
        },
    }
    raw["output"]["fields"] = {"": "string", "status": "   ", "legacy key": "opaque"}

    issues = TaskDocument.model_validate(raw).semantic_issues(for_execution=False)
    by_path = {(issue.path, issue.code) for issue in issues}

    assert ("retention.explicit.audio.consent_policy", "audio_consent_required") in by_path
    assert ("output.fields", "output_field_name_required") in by_path
    assert ("output.fields.status", "output_field_type_required") in by_path
    assert not any(issue.path == "output.fields.legacy key" for issue in issues)


def test_explicit_retention_requires_supported_transcript_and_audit_content() -> None:
    raw = deepcopy(yaml.safe_load(Path("templates/call-task.yaml").read_text()))
    raw["retention"] = {
        "mode": "explicit",
        "explicit": {
            "audio": {"capture": None, "policy": "discard_after_call", "ttl": None},
            "transcript": {"content": "metadata_only", "policy": "duration", "ttl": "P7D"},
            "result": {"policy": "until_deleted", "ttl": None},
            "audit_log": {"content": None, "policy": "duration", "ttl": "P30D"},
        },
    }

    issues = TaskDocument.model_validate(raw).semantic_issues(for_execution=False)

    assert {
        (issue.path, issue.code)
        for issue in issues
        if issue.path.endswith((".capture", ".content"))
    } == {
        ("retention.explicit.audio.capture", "audio_capture_required"),
        ("retention.explicit.transcript.content", "invalid_retention_content"),
        ("retention.explicit.audit_log.content", "invalid_retention_content"),
    }


@pytest.mark.parametrize(
    ("path", "value", "code"),
    [
        ("conversation.language.primary_locale", "invalid_locale_tag!", "invalid_locale"),
        ("output.summary_language", "invalid_locale_tag!", "invalid_locale"),
        ("conversation.retry.retry_on", [], "retry_conditions_required"),
        ("conversation.retry.max_additional_attempts", 0, "retry_attempts_required"),
        ("human_control.ephemeral_input.single_use", False, "ephemeral_single_use_required"),
        (
            "conversation.exception_templates.protected_data_request",
            "  ",
            "exception_template_required",
        ),
        ("schedule.expires_at", "2099-01-01T10:00:00", "timestamp_timezone_required"),
        ("schedule.allowed_window.start_local", "09:00:00+01:00", "invalid_local_time"),
        ("schedule.timezone", "../invalid", "invalid_timezone"),
    ],
)
def test_policy_semantics_point_to_editable_fields(path, value, code):
    raw = yaml.safe_load(Path("templates/call-task.yaml").read_text())
    keys = path.split(".")
    parent = raw
    for key in keys[:-1]:
        parent = parent[key]
    parent[keys[-1]] = value
    doc = TaskDocument.model_validate(raw)
    assert (path, code) in {
        (issue.path, issue.code) for issue in doc.semantic_issues(for_execution=False)
    }


def test_accepting_a_price_is_off_by_default_and_needs_an_amount() -> None:
    raw = yaml.safe_load(Path("templates/call-task.yaml").read_text())
    del raw["authority"]["accept_within_limit"]  # saved before the choice existed
    task = TaskDocument.model_validate(raw)
    assert task.authority.accept_within_limit is False

    def codes() -> set[str]:
        return {issue.code for issue in task.semantic_issues(for_execution=False)}

    assert "accept_without_limit" not in codes()
    task.authority.accept_within_limit = True
    assert "accept_without_limit" in codes()
    task.authority.monetary_limit.amount = "100"
    assert "accept_without_limit" not in codes()
