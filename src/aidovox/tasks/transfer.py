"""Scenario files: export a task document as YAML and import one into another account.

A scenario refers to people and an outgoing line by ids that exist only in one
installation. Export replaces them with placeholders; import resolves them against the
importing account. Values from «People and data» are never part of a scenario: the
document only names which fields may be disclosed.
"""

from __future__ import annotations

from datetime import UTC, datetime

import yaml
from pydantic import ValidationError

from .schema import TaskDocument

FORMAT = "aidovox-scenario/1"
OWNER = "<owner-profile-id>"
DEFAULT_LINE = "default"
MAX_SIZE = 1 << 20
HEADER = (
    "# AidoVox scenario. The caller, the represented person and the outgoing line\n"
    "# are chosen again on import; values from «People and data» are not included.\n"
)


class ScenarioImportError(ValueError):
    """The file is not a scenario this version can import."""

    def __init__(self, message: str, issues: list[dict] | None = None) -> None:
        super().__init__(message)
        self.issues = issues or []


def export_scenario(document: TaskDocument, app_version: str) -> str:
    data = document.model_dump(mode="json")
    data["participants"]["caller"]["person_profile_id"] = OWNER
    data["participants"]["represented_party"]["person_profile_id"] = None
    data["runtime"]["telephony_profile"] = DEFAULT_LINE
    wrapped = {
        "format": FORMAT,
        "app_version": app_version,
        "exported_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "document": data,
    }
    return HEADER + yaml.safe_dump(wrapped, allow_unicode=True, sort_keys=False, width=100)


def import_scenario(
    text: str, *, owner_id: str, people: set[str], lines: list[dict]
) -> TaskDocument:
    """Parse an exported file or a bare task document and bind it to this account."""
    if len(text.encode()) > MAX_SIZE:
        raise ScenarioImportError("The file is too large")
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as error:
        raise ScenarioImportError("The file is not valid YAML") from error
    if not isinstance(data, dict):
        raise ScenarioImportError("The file does not contain a scenario")
    if "format" in data:
        if data["format"] != FORMAT:
            raise ScenarioImportError("Unsupported scenario format")
        data = data.get("document")
        if not isinstance(data, dict):
            raise ScenarioImportError("The file does not contain a scenario")
    participants = data.get("participants")
    if isinstance(participants, dict):
        caller = participants.get("caller")
        if isinstance(caller, dict) and caller.get("person_profile_id") not in people:
            caller["person_profile_id"] = owner_id
        represented = participants.get("represented_party")
        if isinstance(represented, dict) and represented.get("person_profile_id") not in people:
            represented["person_profile_id"] = None
    runtime = data.get("runtime")
    if isinstance(runtime, dict) and runtime.get("telephony_profile") not in {
        line["id"] for line in lines
    }:
        default = next((line["id"] for line in lines if line.get("default")), None)
        runtime["telephony_profile"] = default or DEFAULT_LINE
    try:
        return TaskDocument.model_validate(data)
    except ValidationError as error:
        issues = [
            {"path": ".".join(str(part) for part in item["loc"]), "message": item["msg"]}
            for item in error.errors()
        ]
        raise ScenarioImportError("The scenario does not match this version", issues) from error
