from __future__ import annotations

from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated, Any, Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from aidovox import __version__
from aidovox.auth import Principal, get_principal
from aidovox.calls.evidence import EvidenceClaim
from aidovox.calls.fakes import TestDecision
from aidovox.calls.service import CallError
from aidovox.tasks.cases import (
    CaseError,
    DraftShapeError,
    answer_fields,
    apply_case,
    get_case,
    list_cases,
    with_case,
)
from aidovox.tasks.schema import TaskDocument
from aidovox.tasks.transfer import ScenarioImportError, export_scenario, import_scenario


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ScenarioFile(Body):
    yaml: str = Field(min_length=1)


class CaseDraft(Body):
    # The draft the case shapes, often still empty; only the result must be a valid
    # document. It is returned for review, not saved.
    document: dict[str, Any]
    answers: dict[str, str | list[str] | None] = Field(default_factory=dict, max_length=40)
    locale: str | None = Field(default=None, max_length=16)


class TaskWrite(Body):
    document: TaskDocument
    expected_revision: int = Field(ge=1)


class Start(Body):
    snapshot_id: str
    idempotency_key: str = Field(min_length=8, max_length=128)
    test_driver_confirmed: Literal[True]


class Turn(Body):
    request_id: str = Field(min_length=8, max_length=128)
    text: str = Field(min_length=1, max_length=4000)
    decision: TestDecision = Field(default_factory=TestDecision)


class Control(Body):
    operation: Literal["pause", "resume", "stop", "coach"]
    text: str = Field(default="", max_length=2000)


class Approval(Body):
    approval_id: str
    approved: bool


def access(scope: str, *, human: bool = False):
    async def dependency(request: Request, principal: Annotated[Principal, Depends(get_principal)]):
        auth = request.app.state.auth
        auth.require_scope(principal, scope)
        if human and principal.auth_kind != "session":
            raise CallError("human_session_required", 403)
        if request.method not in {"GET", "HEAD"} and principal.auth_kind == "session":
            auth.require_csrf(principal, request.headers.get("X-CSRF-Token"))
        return principal

    return dependency


def template_document() -> TaskDocument:
    packaged = Path(__file__).parents[1] / "call-task.yaml"
    source = Path(__file__).parents[3] / "templates" / "call-task.yaml"
    return TaskDocument.from_yaml(packaged if packaged.exists() else source)


def task_payload(record) -> dict:
    return {
        "id": record.id,
        "title": record.title,
        "status": record.status,
        "revision": record.current_revision,
        "document": record.revision.document.model_dump(mode="json"),
        "effective_disclosures": [
            item.model_dump(mode="json") for item in record.revision.effective_disclosures
        ]
        if record.revision.effective_disclosures is not None
        else None,
    }


def build_api_router() -> APIRouter:
    router = APIRouter(prefix="/api")

    @router.get("/tasks/schema")
    async def schema(p: Annotated[Principal, Depends(access("tasks:read"))]):
        return TaskDocument.model_json_schema()

    @router.get("/tasks/template")
    async def template(p: Annotated[Principal, Depends(access("tasks:read"))]):
        return template_document().model_dump(mode="json")

    @router.get("/cases")
    async def cases(p: Annotated[Principal, Depends(access("tasks:read"))], locale: str = ""):
        return list_cases(locale)

    @router.post("/cases/{case_id}/draft")
    async def case_draft(
        case_id: str, body: CaseDraft, p: Annotated[Principal, Depends(access("tasks:read"))]
    ):
        try:
            get_case(case_id)
        except KeyError:
            raise HTTPException(404, {"code": "case_not_found"}) from None
        try:
            document = apply_case(body.document, case_id, body.answers, body.locale)
        except CaseError as error:
            detail = {"code": "invalid_case_answers", "fields": error.fields}
            raise HTTPException(422, detail) from None
        except DraftShapeError as error:
            raise HTTPException(422, {"code": "invalid_document", "path": error.path}) from None
        try:
            draft = TaskDocument.model_validate(document)
        except ValidationError as error:
            # For example a title that grows past its limit with a long organization name.
            fields = answer_fields(case_id, body.locale, error.errors())
            raise HTTPException(422, {"code": "invalid_case_answers", "fields": fields}) from None
        return {"document": draft.model_dump(mode="json")}

    @router.get("/tasks")
    async def tasks(request: Request, p: Annotated[Principal, Depends(access("tasks:read"))]):
        return [
            with_case(dict(row))
            for row in request.app.state.database.connection.execute(
                """SELECT t.id, t.title, t.status, t.current_revision,
                json_extract(r.document,'$.metadata.tags') AS tags,
                json_extract(r.document,'$.target.organization') AS recipient,
                json_extract(r.document,'$.target.phone_number') AS phone,
                json_extract(r.document,'$.schedule.not_before') AS scheduled,
                EXISTS(SELECT 1 FROM preflight_snapshots p WHERE p.revision_id=r.id AND
                    p.invalidated_at IS NULL AND p.confirmed_at IS NOT NULL) AS confirmed
                FROM call_tasks t JOIN task_revisions r ON r.task_id=t.id AND
                    r.revision=t.current_revision
                WHERE t.account_id = ? ORDER BY t.updated_at DESC LIMIT 100""",
                (p.account_id,),
            )
        ]

    @router.post("/tasks", status_code=201)
    async def create_task(
        document: TaskDocument,
        request: Request,
        p: Annotated[Principal, Depends(access("tasks:write"))],
    ):
        return task_payload(request.app.state.tasks.create(p.account_id, document))

    @router.post("/tasks/import", status_code=201)
    async def import_task(
        body: ScenarioFile,
        request: Request,
        p: Annotated[Principal, Depends(access("tasks:write"))],
    ):
        state = request.app.state
        people = {person.id for person in state.identity_vault.list_people(p.account_id)}
        try:
            document = import_scenario(
                body.yaml,
                owner_id=state.identity_vault.owner(p.account_id).id,
                people=people,
                lines=state.telephony.lines(p.account_id),
            )
        except ScenarioImportError as error:
            raise HTTPException(422, {"message": str(error), "issues": error.issues}) from error
        return task_payload(state.tasks.create(p.account_id, document))

    @router.get("/tasks/{task_id}/export")
    async def export_task(
        task_id: str, request: Request, p: Annotated[Principal, Depends(access("tasks:read"))]
    ):
        record = request.app.state.tasks.get(p.account_id, task_id)
        name = quote(f"{record.title}.yaml")
        return Response(
            export_scenario(record.revision.document, __version__),
            media_type="application/yaml; charset=utf-8",
            headers={
                "Content-Disposition": "attachment; filename=scenario.yaml; "
                f"filename*=UTF-8''{name}"
            },
        )

    @router.get("/tasks/{task_id}")
    async def get_task(
        task_id: str, request: Request, p: Annotated[Principal, Depends(access("tasks:read"))]
    ):
        return task_payload(request.app.state.tasks.get(p.account_id, task_id))

    @router.put("/tasks/{task_id}")
    async def update_task(
        task_id: str,
        body: TaskWrite,
        request: Request,
        p: Annotated[Principal, Depends(access("tasks:write"))],
    ):
        return task_payload(
            request.app.state.tasks.save_revision(
                p.account_id, task_id, body.document, expected_revision=body.expected_revision
            )
        )

    @router.post("/tasks/{task_id}/validate")
    async def validate(
        task_id: str, request: Request, p: Annotated[Principal, Depends(access("tasks:write"))]
    ):
        issues = request.app.state.tasks.validation_issues(
            p.account_id, task_id, for_execution=True
        )
        return {
            "valid": not issues,
            "issues": [i.model_dump() for i in issues],
            "can_call": False,
            "production_blocker": "real_adapters_not_implemented",
        }

    @router.post("/tasks/{task_id}/preflight", status_code=201)
    async def preflight(
        task_id: str, request: Request, p: Annotated[Principal, Depends(access("tasks:write"))]
    ):
        snapshot = request.app.state.tasks.create_preflight(p.account_id, task_id)
        # No context values in client preview; all disclosures in this run are synthetic.
        return {
            "snapshot": snapshot.model_dump(mode="json", exclude={"context_values"}),
            "confirmed": False,
            "purpose": "synthetic_text_only",
            "can_call": False,
        }

    @router.post("/preflights/{snapshot_id}/confirm")
    async def confirm(
        snapshot_id: str,
        request: Request,
        p: Annotated[Principal, Depends(access("tasks:write", human=True))],
    ):
        request.app.state.tasks.confirm_preflight(p.account_id, snapshot_id)
        return {"confirmed": True, "purpose": "synthetic_text_only"}

    @router.get("/preflights/{snapshot_id}")
    async def review_preflight(
        snapshot_id: str,
        request: Request,
        p: Annotated[Principal, Depends(access("tasks:read", human=True))],
    ):
        tasks = request.app.state.tasks
        snapshot = tasks.get_fresh_preflight(p.account_id, snapshot_id)
        row = request.app.state.database.connection.execute(
            "SELECT task_id FROM preflight_snapshots WHERE id = ? AND account_id = ?",
            (snapshot_id, p.account_id),
        ).fetchone()
        return {
            "snapshot": snapshot.model_dump(mode="json", exclude={"context_values"}),
            "task": task_payload(tasks.get(p.account_id, row["task_id"])),
        }

    @router.get("/people")
    async def people(request: Request, p: Annotated[Principal, Depends(access("tasks:read"))]):
        return [
            asdict(person) for person in request.app.state.identity_vault.list_people(p.account_id)
        ]

    @router.get("/identity-catalog")
    async def identity_catalog(
        request: Request,
        p: Annotated[Principal, Depends(access("tasks:read"))],
        include_values: bool = False,
    ):
        vault = request.app.state.identity_vault
        # Metadata is always projected; values only for callers that ask for them
        # (the personal-data screen does, the task picker deliberately does not).
        if include_values:
            fields = request.app.state.database.connection.execute(
                "SELECT id, person_id, reference_key, field_type, label, expires_at, "
                "confirmed_at, confirmed_by, version, value FROM identity_fields "
                "WHERE account_id = ? ORDER BY label, id",
                (p.account_id,),
            )
        else:
            fields = request.app.state.database.connection.execute(
                "SELECT id, person_id, reference_key, field_type, label, expires_at, "
                "confirmed_at, confirmed_by, version FROM identity_fields "
                "WHERE account_id = ? ORDER BY label, id",
                (p.account_id,),
            )
        return {
            "people": [asdict(person) for person in vault.list_people(p.account_id)],
            "fields": [dict(row) for row in fields],
            "groups": [asdict(group) for group in vault.list_groups(p.account_id)],
            "field_types": [
                asdict(field_type) for field_type in vault.list_field_types(p.account_id)
            ],
        }

    @router.post("/simulation-demo", status_code=201)
    async def demo(
        request: Request, p: Annotated[Principal, Depends(access("tasks:write", human=True))]
    ):
        owner = request.app.state.identity_vault.owner(p.account_id)
        raw = template_document().model_dump(mode="json")
        raw["metadata"]["title"] = "Synthetic service enquiry"
        raw["participants"]["caller"]["person_profile_id"] = owner.id
        raw["identity"]["ai_disclosure"]["text"] = "This is a synthetic text simulation."
        raw["target"]["phone_number"] = "+" + "1" + "0" * 10
        raw["schedule"]["timezone"] = "Etc/UTC"
        raw["schedule"]["expires_at"] = (datetime.now(UTC) + timedelta(days=7)).isoformat()
        raw["schedule"]["allowed_window"].update(start_local="00:00", end_local="23:59")
        raw["context"]["facts"] = {
            "reference": "synthetic",
            "contact": "synthetic",
            "private": "synthetic",
        }
        raw["disclosure"] = {
            "groups": [],
            "fields": [
                {"ref": "context.facts.reference", "mode": "allowed"},
                {"ref": "context.facts.contact", "mode": "requires_approval"},
                {"ref": "context.facts.private", "mode": "forbidden"},
            ],
        }
        raw["verification"]["fields"] = [
            {"ref": "context.facts.reference", "method": "read_back_and_confirm"},
            {"ref": "output.case_number", "method": "read_back_and_confirm"},
        ]
        raw["conversation"]["language"].update(primary_locale="en", allowed_fallback_locales=[])
        raw["authority"]["monetary_limit"] = {"currency": "XXX", "amount": 0}
        raw["safety"]["max_call_cost"] = {"currency": "XXX", "amount": 0}
        raw["safety"]["max_task_total_cost"] = {"currency": "XXX", "amount": 0}
        raw["written_followup"].update(mode="disabled", channels=[])
        raw["runtime"]["dialogue_driver"] = "builtin_llm"
        raw["output"]["summary_language"] = "en"
        return task_payload(
            request.app.state.tasks.create(p.account_id, TaskDocument.model_validate(raw))
        )

    @router.post("/simulations", status_code=201)
    async def start(
        body: Start, request: Request, p: Annotated[Principal, Depends(access("calls:start"))]
    ):
        return request.app.state.simulations.start(
            p.account_id, body.snapshot_id, body.idempotency_key
        )

    @router.get("/simulations")
    async def simulations(
        request: Request, p: Annotated[Principal, Depends(access("reports:read"))]
    ):
        return request.app.state.simulations.list(p.account_id)

    @router.get("/simulations/{call_id}")
    async def get_call(
        call_id: str,
        request: Request,
        p: Annotated[Principal, Depends(access("reports:read"))],
        after: int = 0,
    ):
        return request.app.state.simulations.get(p.account_id, call_id, after=max(0, after))

    @router.post("/simulations/{call_id}/turns")
    async def turn(
        call_id: str,
        body: Turn,
        request: Request,
        p: Annotated[Principal, Depends(access("calls:control"))],
    ):
        return request.app.state.simulations.turn(
            p.account_id, call_id, body.request_id, body.text, body.decision
        )

    @router.post("/simulations/{call_id}/control")
    async def control(
        call_id: str,
        body: Control,
        request: Request,
        p: Annotated[Principal, Depends(access("calls:control"))],
    ):
        if body.operation == "coach" and not body.text.strip():
            raise HTTPException(422, {"code": "coaching_text_required"})
        return request.app.state.simulations.control(
            p.account_id, call_id, body.operation, body.text
        )

    @router.post("/simulations/{call_id}/approval")
    async def approval(
        call_id: str,
        body: Approval,
        request: Request,
        p: Annotated[Principal, Depends(access("calls:control", human=True))],
    ):
        return request.app.state.simulations.approve(
            p.account_id, call_id, body.approval_id, body.approved
        )

    @router.post("/simulations/{call_id}/verification")
    async def verification(
        call_id: str,
        body: EvidenceClaim,
        request: Request,
        p: Annotated[Principal, Depends(access("calls:control", human=True))],
    ):
        return request.app.state.simulations.annotate(p.account_id, call_id, body)

    return router
