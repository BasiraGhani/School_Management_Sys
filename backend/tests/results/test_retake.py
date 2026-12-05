"""Retake sheets and the final outcome (P6-06). Ali passes; Zahra is conditional (MATH)."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import AuditLog
from app.core.permissions import Role
from tests.academics.helpers import field_codes
from tests.auth.helpers import error_code
from tests.marks.helpers import H, mark
from tests.results.test_api import Results


class Retake(Results):
    def computed(self, *, finalize: bool = True) -> None:
        self.fill_all()
        assert self.client.post(self.url("compute"), headers=self.admin).status_code == 200
        if finalize:
            assert self.client.post(self.url("finalize"), headers=self.admin).status_code == 200

    def open_retake(self) -> dict[str, Any]:
        exam: dict[str, Any] = self.client.post(
            "/api/v1/exams",
            headers=self.admin,
            json={
                "academic_year_id": self.exam["academic_year_id"],
                "name": "Retake",
                "kind": "retake",
            },
        ).json()
        self.client.post(f"/api/v1/exams/{exam['id']}/open", headers=self.admin)
        return exam

    def retake_sheets(self, exam: dict[str, Any]) -> Any:
        return self.client.get(
            f"/api/v1/exams/{exam['id']}/mark-sheets",
            headers=self.admin,
            params={"section_id": self.a["id"]},
        )

    def apply(self) -> Any:
        return self.client.post(self.url("apply-retake"), headers=self.admin)


@pytest.fixture
def school(client: TestClient, headers: H) -> Retake:
    return Retake(client, headers)


def zahra_of(data: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = next(r for r in data["results"] if r["first_name"] == "Zahra")
    return result


# --- retake sheets ----------------------------------------------------------------------------


def test_retake_sheets_need_final_results(client: TestClient, school: Retake) -> None:
    school.computed(finalize=False)
    exam = school.open_retake()

    response = school.retake_sheets(exam)

    assert (response.status_code, error_code(response)) == (409, "results_not_final")


def test_retake_sheets_offer_only_failed_subjects_of_conditional_students(
    client: TestClient, school: Retake
) -> None:
    school.computed()
    exam = school.open_retake()

    sheets = school.retake_sheets(exam).json()["sheets"]

    assert [(s["subject_code"], s["total"]) for s in sheets] == [("MATH", 1)]
    rows = client.get(f"/api/v1/mark-sheets/{sheets[0]['id']}", headers=school.admin).json()["rows"]
    assert [r["first_name"] for r in rows] == ["Zahra"]
    assert (
        client.get(f"/api/v1/mark-sheets/{sheets[0]['id']}", headers=school.admin).json()[
            "max_marks"
        ]
        == 100
    )


def test_retake_marks_only_for_a_failed_subject(client: TestClient, school: Retake) -> None:
    school.computed()
    exam = school.open_retake()
    math = school.retake_sheets(exam).json()["sheets"][0]

    response = school.enter(school.admin, math, mark(school.ali, 70))

    assert field_codes(response) == {("0.enrollment_id", "not_retaking")}


# --- apply ------------------------------------------------------------------------------------


def fill_retake(school: Retake, exam: dict[str, Any], **zahra: Any) -> dict[str, Any]:
    math = school.retake_sheets(exam).json()["sheets"][0]
    assert school.enter(school.admin, math, mark(school.zahra, **zahra)).status_code == 200
    assert school.post(school.admin, math, "submit").status_code == 200
    assert school.post(school.admin, math, "lock").status_code == 200
    return math


@pytest.mark.parametrize(
    ("zahra", "expected"),
    [({"value": 55}, "pass"), ({"value": 39}, "fail"), ({"absent": True}, "fail")],
)
def test_the_final_outcome_from_the_retake(
    client: TestClient, school: Retake, zahra: dict[str, Any], expected: str
) -> None:
    school.computed()
    fill_retake(school, school.open_retake(), **zahra)

    response = school.apply()

    assert response.status_code == 200, response.text
    data = response.json()
    result = zahra_of(data)
    assert (result["outcome"], result["final_outcome"]) == ("conditional", expected)
    math = next(s for s in result["subjects"] if s["subject_code"] == "MATH")
    assert math["retake_marks"] == zahra.get("value")
    ali = next(r for r in data["results"] if r["first_name"] == "Ali")
    assert (ali["outcome"], ali["final_outcome"], ali["rank"]) == ("pass", None, 1)


def test_applying_twice_gives_the_same_result(
    client: TestClient, school: Retake, db_session: Session
) -> None:
    school.computed()
    fill_retake(school, school.open_retake(), value=60)

    first = school.apply().json()
    second = school.apply().json()

    assert [(r["first_name"], r["final_outcome"]) for r in first["results"]] == [
        (r["first_name"], r["final_outcome"]) for r in second["results"]
    ]
    entries = db_session.scalars(
        select(AuditLog.summary).where(AuditLog.summary.like("Applied the retake%"))
    ).all()
    assert entries == ["Applied the retake to Grade 7 A: 1 pass"] * 2


def test_apply_needs_final_results_and_locked_retake_sheets(
    client: TestClient, school: Retake
) -> None:
    school.computed(finalize=False)
    not_final = school.apply()
    client.post(school.url("finalize"), headers=school.admin)
    no_exam = school.apply()
    exam = school.open_retake()
    math = school.retake_sheets(exam).json()["sheets"][0]
    school.enter(school.admin, math, mark(school.zahra, 50))
    draft = school.apply()

    assert error_code(not_final) == "results_not_final"
    assert error_code(no_exam) == "sheets_not_locked"
    assert no_exam.json()["error"]["details"]["sheets"][0]["status"] == "missing"
    assert error_code(draft) == "sheets_not_locked"
    assert draft.json()["error"]["details"]["sheets"][0]["status"] == "draft"


def test_a_retake_sheet_can_be_unlocked_while_results_are_final(
    client: TestClient, school: Retake
) -> None:
    school.computed()
    math = fill_retake(school, school.open_retake(), value=30)

    response = school.post(school.admin, math, "unlock", {"reason": "Re-marked"})

    assert response.status_code == 200
    assert response.json()["status"] == "draft"


@pytest.mark.parametrize("role", [Role.REGISTRAR, Role.TEACHER])
def test_applying_needs_results_compute(
    client: TestClient, headers: H, school: Retake, role: Role
) -> None:
    response = client.post(school.url("apply-retake"), headers=headers[role])

    assert response.status_code == 403


def test_an_unknown_section_is_404(client: TestClient, school: Retake) -> None:
    response = client.post("/api/v1/sections/9999/results/apply-retake", headers=school.admin)

    assert response.status_code == 404
