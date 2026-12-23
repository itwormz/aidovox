from __future__ import annotations

import copy
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError
from support import fictional_number

from aidovox.tasks import cases
from aidovox.tasks.brief import blank_document
from aidovox.tasks.cases import (
    CATALOG,
    PLACEHOLDER,
    CaseError,
    Catalog,
    apply_case,
    case_view,
    list_cases,
    with_case,
)
from aidovox.tasks.schema import TaskDocument
from aidovox.web.api import template_document

PHONE = fictional_number(1)
# The same number as a person might type it.
TYPED = f"{PHONE[:2]} ({PHONE[2:5]}) {PHONE[5:8]}-{PHONE[8:]}"


def blank(locale: str = "ru") -> dict:
    return blank_document(
        template_document(), owner_id="p1", line_id="default", timezone="Etc/UTC", locale=locale
    )


def full_answers(case, option: int = 0) -> dict:
    """Answer every question; choices take the option at ``option`` (or the last one)."""
    answers = {"organization": "Example Service", "phone_number": PHONE}
    for question in case.questions:
        if question.kind == "choice":
            answers[question.key] = question.options[min(option, len(question.options) - 1)].value
        elif question.kind == "lines":
            answers[question.key] = ["First point", "Second point"]
        else:
            answers[question.key] = f"Synthetic {question.key}"
    return answers


@pytest.mark.parametrize("case", CATALOG.cases, ids=lambda case: case.id)
@pytest.mark.parametrize("locale", ["ru", "en"])
@pytest.mark.parametrize("option", [0, 1, 2])
def test_every_case_and_option_builds_a_clean_draft(case, locale, option):
    document = apply_case(blank(locale), case.id, full_answers(case, option), locale)
    task = TaskDocument.model_validate(document)
    assert task.semantic_issues(for_execution=False) == ()
    assert not PLACEHOLDER.search(task.model_dump_json())
    assert task.target.organization == "Example Service" and task.target.phone_number == PHONE
    assert f"case:{case.id}" in task.metadata.tags


@pytest.mark.parametrize("case", CATALOG.cases, ids=lambda case: case.id)
def test_minimal_answers_drop_lines_about_unanswered_questions(case):
    answers = {"organization": "Example Service", "phone_number": PHONE}
    for question in case.questions:
        if question.required or question.needed_by(answers):
            answers[question.key] = (
                question.options[0].value if question.kind == "choice" else "Synthetic"
            )
    document = apply_case(blank(), case.id, answers, "ru")
    task = TaskDocument.model_validate(document)
    assert task.semantic_issues(for_execution=False) == ()
    assert not PLACEHOLDER.search(task.model_dump_json())


def test_answers_go_to_facts_private_notes_and_authority():
    original = blank()
    snapshot = copy.deepcopy(original)
    answers = {
        "organization": "Example Gym",
        "phone_number": TYPED,
        "service": "Gold membership",
        "account": "SYN-42",
        "offers": "accept_if",
        "offer_condition": "half price for a year",
    }
    document = apply_case(original, "cancel_service", answers, "en")
    assert original == snapshot  # the caller's draft is never changed
    assert document["target"]["phone_number"] == PHONE
    assert document["context"]["facts"] == {"account": "SYN-42"}
    assert {"ref": "context.facts.account", "mode": "allowed"} in document["disclosure"]["fields"]
    assert "accept_retention_offer_meeting_condition" in document["authority"]["allowed_actions"]
    assert any("half price for a year" in line for line in document["conversation"]["strategy"])
    # Unanswered optional questions leave no half-filled lines behind.
    assert not any("Cancellation date" in line for line in document["conversation"]["strategy"])

    price = apply_case(
        blank(),
        "price_check",
        {
            "organization": "Example Shop",
            "phone_number": PHONE,
            "item": "Winter tyres",
            "details": "Fitting time\n\nWarranty",
            "budget": "120",
        },
        "en",
    )
    assert price["context"]["facts"] == {} and price["disclosure"]["fields"] == []
    assert price["context"]["private_notes"].endswith("never says it: 120")
    # A lines answer becomes one required question per line.
    assert price["conversation"]["required_questions"] == ["Fitting time", "Warranty"]


def test_conditional_authority_follows_the_answer():
    base = {
        "organization": "Example Net",
        "phone_number": PHONE,
        "account": "SYN-1",
        "problem": "No internet",
    }
    without = apply_case(blank(), "tech_support", base, "en")
    assert "schedule_visit_within_windows" not in without["authority"]["allowed_actions"]
    visit = apply_case(blank(), "tech_support", {**base, "visit_windows": "Mornings"}, "en")
    assert "schedule_visit_within_windows" in visit["authority"]["allowed_actions"]


def test_cancelling_an_appointment_needs_no_times_and_grants_the_cancellation():
    base = {"organization": "Example Clinic", "phone_number": PHONE, "service": "Dentist"}
    document = apply_case(blank(), "appointment", {**base, "action": "cancel"}, "en")
    assert "cancel_appointment" in document["authority"]["allowed_actions"]
    assert TaskDocument.model_validate(document).semantic_issues(for_execution=False) == ()
    with pytest.raises(CaseError) as error:
        apply_case(blank(), "appointment", {**base, "action": "book"}, "en")
    assert error.value.fields == {"windows": "required", "confirm": "required"}
    booked = apply_case(
        blank(),
        "appointment",
        {**base, "action": "book", "windows": "Mornings", "confirm": "ask_me"},
        "en",
    )
    assert "cancel_appointment" not in booked["authority"]["allowed_actions"]


def test_case_phone_numbers_follow_the_task_rules():
    base = {"organization": "Example Shop", "order_number": "SYN-1", "want": "status"}
    # One digit short of the task's minimum, and digits from another script.
    arabic = "+" + PHONE[1:].translate(str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩"))
    for number in (PHONE[:8], arabic):
        with pytest.raises(CaseError) as error:
            apply_case(blank(), "order_status", {**base, "phone_number": number}, "en")
        assert error.value.fields == {"phone_number": "invalid_phone"}
    assert apply_case(blank(), "order_status", {**base, "phone_number": PHONE[:9]}, "en")


def test_parcel_tracking_follows_who_we_call_and_what_went_wrong():
    base = {"organization": "Example Post", "phone_number": PHONE, "tracking": "SY123456789XX"}
    simple = apply_case(
        blank(), "parcel_tracking", {**base, "who": "carrier", "problem": "where"}, "ru"
    )
    assert simple["identity"]["target_relationship"]["value"] == "получатель"
    assert "open_case" not in simple["authority"]["allowed_actions"]
    assert simple["context"]["facts"] == {"tracking": "SY123456789XX"}
    claim = apply_case(
        blank(), "parcel_tracking", {**base, "who": "shop", "problem": "not_received"}, "en"
    )
    assert claim["identity"]["target_relationship"]["value"] == "customer"
    assert "open_case" in claim["authority"]["allowed_actions"]
    assert "confirm_receipt" in claim["authority"]["forbidden_actions"]
    assert any("carrier" in line for line in claim["conversation"]["strategy"])


def test_invalid_answers_are_reported_per_question():
    with pytest.raises(CaseError) as error:
        apply_case(
            blank(),
            "cancel_service",
            {
                "organization": "Example",
                "phone_number": "555",
                "offers": "accept_if",
                "service": ["not", "text"],
                "surprise": "x",
            },
            "ru",
        )
    assert error.value.fields == {
        "surprise": "unknown_question",
        "phone_number": "invalid_phone",
        "service": "text_expected",
        "account": "required",
        "offer_condition": "required",
    }
    with pytest.raises(CaseError) as error:
        apply_case(
            blank(),
            "order_status",
            {"organization": "E", "phone_number": PHONE, "order_number": "1", "want": "later"},
            "ru",
        )
    assert error.value.fields == {"want": "invalid_choice"}
    with pytest.raises(KeyError):
        apply_case(blank(), "missing", {}, "ru")


def test_case_views_are_localised_and_list_common_questions_first():
    [russian] = [case for case in list_cases("ru-RU") if case["id"] == "appointment"]
    [english] = [case for case in list_cases("es") if case["id"] == "appointment"]
    assert russian["title"] == "Записаться или перенести запись"
    assert english["title"] == "Book or move an appointment"
    assert [q["key"] for q in russian["questions"][:3]] == [
        "organization",
        "phone_number",
        "contact",
    ]
    reference = next(q for q in english["questions"] if q["key"] == "reference")
    assert reference["shared"] is True and reference["required"] is False
    action = next(q for q in english["questions"] if q["key"] == "action")
    assert [o["value"] for o in action["options"]] == ["book", "reschedule", "cancel"]
    order = case_view(next(c for c in CATALOG.cases if c.id == "order_status"), "en")
    windows = next(q for q in order["questions"] if q["key"] == "windows")
    assert windows["required_when"] == {"want": "reschedule"}


def test_catalog_rejects_unknown_placeholders_and_duplicate_keys():
    data = CATALOG.model_dump()
    broken = copy.deepcopy(data)
    broken["cases"][0]["document"]["en"]["objective"]["primary"] = "Book {nothing}"
    with pytest.raises(ValidationError, match="unknown placeholders"):
        Catalog.model_validate(broken)
    duplicate = copy.deepcopy(data)
    duplicate["cases"][0]["questions"] = [
        *duplicate["cases"][0]["questions"],
        copy.deepcopy(data["common"][0]),
    ]
    with pytest.raises(ValidationError, match="unique"):
        Catalog.model_validate(duplicate)


def price_check_answers() -> dict:
    """Required price_check answers plus the private budget."""
    case = next(case for case in CATALOG.cases if case.id == "price_check")
    answers = {}
    for question in case.questions:
        if question.private:
            answers[question.key] = "Up to 100"
        elif question.required or question.needed_by(answers):
            answers[question.key] = (
                question.options[0].value if question.kind == "choice" else "Synthetic"
            )
    return answers


def test_cases_api_lists_and_shapes_drafts(instance):
    _app, client, _account, _task, _snapshot = instance
    cases = client.get("/api/cases?locale=ru").json()
    assert [case["id"] for case in cases] == [case.id for case in CATALOG.cases]
    draft = client.get("/api/tasks/template").json()
    # The web editor starts the wizard from an empty draft that is not valid yet.
    draft["target"].update(organization="", phone_number="")
    answers = {
        "organization": "Example Clinic",
        "phone_number": PHONE,
        "action": "book",
        "service": "Dentist check-up",
        "windows": "Weekdays after 5 pm",
        "confirm": "ask_me",
    }
    response = client.post(
        "/api/cases/appointment/draft",
        json={"document": draft, "answers": answers, "locale": "en"},
    )
    assert response.status_code == 200, response.text
    document = response.json()["document"]
    assert document["objective"]["primary"] == "Book an appointment: Dentist check-up"
    assert "confirm_time" in document["authority"]["requires_approval"]
    # Nothing is saved until the user reviews the draft.
    assert all(
        task["title"] != document["metadata"]["title"] for task in client.get("/api/tasks").json()
    )

    invalid = client.post(
        "/api/cases/appointment/draft",
        json={"document": draft, "answers": {"organization": "X"}, "locale": "en"},
    )
    assert invalid.status_code == 422
    assert invalid.json()["detail"]["fields"]["phone_number"] == "required"
    long_name = client.post(
        "/api/cases/appointment/draft",
        json={"document": draft, "answers": {**answers, "organization": "N" * 200}},
    )
    assert long_name.status_code == 422
    # The title grows past its limit; the wizard marks the answer that made it so.
    assert long_name.json()["detail"]["fields"] == {"organization": "too_long"}
    broken = client.post(
        "/api/cases/appointment/draft",
        json={"document": {**draft, "target": None}, "answers": answers},
    )
    assert broken.status_code == 422
    assert broken.json()["detail"] == {"code": "invalid_document", "path": "target"}
    for value in (["unexpected"], []):  # an empty list is not text either
        notes = copy.deepcopy(draft)
        notes["context"]["private_notes"] = value
        budget = client.post(
            "/api/cases/price_check/draft",
            json={
                "document": notes,
                "answers": {
                    "organization": "Example Shop",
                    "phone_number": PHONE,
                    **price_check_answers(),
                },
            },
        )
        assert budget.status_code == 422, budget.text
        assert budget.json()["detail"] == {
            "code": "invalid_document",
            "path": "context.private_notes",
        }
    missing = client.post("/api/cases/nothing/draft", json={"document": draft, "answers": {}})
    assert missing.status_code == 404


def web_blank(template: dict) -> dict:
    """The empty draft the web editor builds before the wizard (workspace.js blankDraft)."""
    draft = copy.deepcopy(template)
    draft["metadata"].update(title="New call", tags=[])
    draft["target"].update(organization="", phone_number="")
    draft["objective"] = {
        "primary": "",
        "success_criteria": ["Question answered"],
        "acceptable_outcomes": ["Next step agreed"],
    }
    draft["authority"].update(
        allowed_actions=["request_information"], requires_approval=["make_commitment"]
    )
    draft["context"] = {
        "facts": {},
        "assumptions": [],
        "unknowns": [],
        "private_notes": "",
        "shareable_notes": "",
    }
    draft["disclosure"] = {"fields": [], "groups": []}
    draft["verification"]["fields"] = []
    draft["conversation"].update(opening="", strategy=[], required_questions=[])
    draft["conversation"]["ivr"]["preferred_departments"] = []
    for money in (
        draft["safety"]["max_call_cost"],
        draft["safety"]["max_task_total_cost"],
        draft["authority"]["monetary_limit"],
    ):
        money.update(amount=0, currency="XXX")
    draft["written_followup"] = {
        "mode": "disabled",
        "channels": [],
        "request": [],
        "capture_promised_timeframe": False,
    }
    draft["output"] = {"summary_language": "en", "fields": {"status": "string"}}
    return draft


def test_every_case_builds_from_the_web_editor_blank(instance):
    _app, client, _account, _task, _snapshot = instance
    template = client.get("/api/tasks/template").json()
    for case in CATALOG.cases:
        for locale in ("ru", "en"):
            for option in (0, 1, 2):
                response = client.post(
                    f"/api/cases/{case.id}/draft",
                    json={
                        "document": web_blank(template),
                        "answers": full_answers(case, option),
                        "locale": locale,
                    },
                )
                assert response.status_code == 200, (case.id, locale, option, response.text)
                document = response.json()["document"]
                assert document["metadata"]["tags"] == [f"case:{case.id}"]
                assert "status" in document["output"]["fields"]


def test_practice_call_builds_a_valid_task():
    from pathlib import Path

    import yaml

    root = Path(__file__).parents[2]
    scenario = yaml.safe_load((root / "templates/simulations/boot-fitting.yaml").read_text())
    task = apply_case(blank("en"), scenario["case"], scenario["answers"], scenario["locale"])
    assert "confirm_time_within_windows" in task["authority"]["allowed_actions"]
    # The persona is for whoever plays the shop; the assistant must not see it.
    assert "instep pressure" not in str(task)


def test_every_reported_field_of_a_case_has_a_label():
    root = Path(cases.__file__).parents[1]
    static = root / "web/static"
    labels = (static / "workbench.js").read_text() + (static / "workspace.js").read_text()
    stored = yaml.safe_load((root / "tasks/cases.yaml").read_text())["cases"]
    fields = {
        name
        for case in stored
        for part in case["document"].values()
        for name in part.get("output", {}).get("fields", {})
    }
    assert fields
    assert [name for name in sorted(fields) if f"result_{name}:" not in labels] == []


def test_a_scenario_keeps_only_the_case_applied_last():
    first, second = CATALOG.cases[:2]
    document = apply_case(blank("en"), first.id, full_answers(first), "en")
    document["metadata"]["tags"].insert(0, "own")
    document = apply_case(document, second.id, full_answers(second), "en")
    assert document["metadata"]["tags"] == ["own", f"case:{second.id}"]


def test_naming_the_case_of_a_row_leaves_the_row_alone():
    row = {"id": "call", "tags": '["own", "case:returns"]'}
    assert with_case(row) == {"id": "call", "case": "returns"}
    assert with_case(row) == {"id": "call", "case": "returns"}
