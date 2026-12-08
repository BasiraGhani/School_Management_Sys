"""Promotion and year rollover (P6-07)."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import clock
from app.core.audit import AuditLog
from app.core.permissions import Role
from app.modules.enrollments.models import Enrollment
from app.modules.results.engine import FinalOutcome, Outcome
from app.modules.results.models import AnnualResult
from app.modules.students.models import Student
from tests.academics.helpers import Y1405, Y1406, create_year, field_codes
from tests.auth.helpers import error_code
from tests.students.helpers import admit

H = dict[Role, dict[str, str]]


class Years:
    """1405 → 1406. Grades 7, 8 and 12 (the last). 1405: 7A with Ali (pass), Zahra
    (conditional), Omid (fail) and Wali (withdrawn); 12A with Nadia (pass). 1406 has 8A."""

    def __init__(self, client: TestClient, headers: H, db: Session) -> None:
        self.client, self.db = client, db
        admin = self.admin = headers[Role.ADMIN]
        registrar = headers[Role.REGISTRAR]
        self.source = create_year(client, admin, Y1405)
        self.target = create_year(client, admin, Y1406)
        self.grades = {
            level: client.post(
                "/api/v1/grade-levels",
                headers=admin,
                json={"name": f"Grade {level}", "level_number": level},
            ).json()
            for level in (7, 8, 12)
        }
        self.s7a = self.section(self.source, 7, "A")
        self.s12a = self.section(self.source, 12, "A")
        self.t8a = self.section(self.target, 8, "A")
        self.ali = self.enroll("Ali", self.s7a, registrar)
        self.zahra = self.enroll("Zahra", self.s7a, registrar, gender="female")
        self.omid = self.enroll("Omid", self.s7a, registrar)
        self.wali = self.enroll("Wali", self.s7a, registrar)
        self.nadia = self.enroll("Nadia", self.s12a, registrar, gender="female")
        client.post(
            f"/api/v1/enrollments/{self.wali['id']}/withdraw",
            headers=registrar,
            json={"date": clock.today().isoformat(), "reason": "Moved"},
        )
        self.result(self.ali, Outcome.PASS)
        self.result(self.zahra, Outcome.CONDITIONAL)
        self.result(self.omid, Outcome.FAIL)
        self.result(self.nadia, Outcome.PASS)

    def section(self, year: dict[str, Any], level: int, name: str, **extra: Any) -> dict[str, Any]:
        body = {
            "academic_year_id": year["id"],
            "grade_level_id": self.grades[level]["id"],
            "name": name,
            "gender": "mixed",
            **extra,
        }
        response = self.client.post("/api/v1/sections", headers=self.admin, json=body)
        assert response.status_code == 201, response.text
        result: dict[str, Any] = response.json()
        return result

    def enroll(
        self, name: str, section: dict[str, Any], headers: dict[str, str], **student: Any
    ) -> dict[str, Any]:
        s = admit(self.client, headers, first_name=name, **student)
        result: dict[str, Any] = self.client.post(
            "/api/v1/enrollments",
            headers=headers,
            json={"student_id": s["id"], "section_id": section["id"]},
        ).json()
        return result

    def result(
        self,
        enrollment: dict[str, Any],
        outcome: Outcome,
        final: FinalOutcome | None = None,
        finalized: bool = True,
    ) -> None:
        self.db.add(
            AnnualResult(
                enrollment_id=enrollment["id"],
                section_id=enrollment["section_id"],
                total=0,
                max_total=0,
                percentage_x100=0,
                absence_percent_x100=0,
                failed_subjects=0,
                outcome=outcome,
                final_outcome=final,
                computed_at=clock.now_utc(),
                finalized_at=clock.now_utc() if finalized else None,
            )
        )
        self.db.flush()

    def url(self, action: str) -> str:
        return f"/api/v1/academic-years/{self.source['id']}/{action}"

    def preview(self) -> Any:
        return self.client.post(
            self.url("rollover/preview"),
            headers=self.admin,
            json={"target_year_id": self.target["id"]},
        )

    def apply(
        self, sections: list[dict[str, Any]], students: list[dict[str, Any]] | None = None
    ) -> Any:
        return self.client.post(
            self.url("rollover/apply"),
            headers=self.admin,
            json={
                "target_year_id": self.target["id"],
                "sections": sections,
                "students": students or [],
            },
        )

    def target_enrollments(self) -> int:
        count: int = self.db.scalar(
            select(func.count())
            .select_from(Enrollment)
            .where(Enrollment.academic_year_id == self.target["id"])
        )
        return count


@pytest.fixture
def years(client: TestClient, headers: H, db_session: Session) -> Years:
    return Years(client, headers, db_session)


def copy(years: Years, include: bool = False) -> Any:
    return years.client.post(
        years.url("copy-structure"),
        headers=years.admin,
        json={"target_year_id": years.target["id"], "include_assignments": include},
    )


# --- copy structure ---------------------------------------------------------------------------


def test_copy_structure_creates_only_missing_sections(client: TestClient, years: Years) -> None:
    first = copy(years)
    second = copy(years)

    assert first.status_code == 200, first.text
    assert first.json()["created"] == ["Grade 7 A", "Grade 12 A"]
    assert (second.json()["created"], second.json()["skipped"]) == ([], 2)
    listed = client.get(
        "/api/v1/sections", headers=years.admin, params={"academic_year_id": years.target["id"]}
    ).json()
    assert sorted(f"{s['grade_level_name']} {s['name']}" for s in listed["items"]) == [
        "Grade 12 A",
        "Grade 7 A",
        "Grade 8 A",
    ]


def test_copy_structure_can_bring_teachers_along(client: TestClient, years: Years) -> None:
    math = client.post(
        "/api/v1/subjects", headers=years.admin, json={"name": "Mathematics", "code": "MATH"}
    ).json()
    client.put(
        f"/api/v1/grade-levels/{years.grades[7]['id']}/subjects",
        headers=years.admin,
        json=[{"subject_id": math["id"], "sort_order": 1}],
    )
    karim = client.post(
        "/api/v1/staff",
        headers=years.admin,
        json={"first_name": "Karim", "gender": "male", "staff_type": "teacher"},
    ).json()
    client.put(
        f"/api/v1/sections/{years.s7a['id']}/class-teacher",
        headers=years.admin,
        json={"staff_id": karim["id"]},
    )
    client.put(
        f"/api/v1/sections/{years.s7a['id']}/assignments",
        headers=years.admin,
        json=[{"subject_id": math["id"], "staff_id": karim["id"]}],
    )

    result = copy(years, include=True).json()

    assert (result["class_teachers"], result["assignments"]) == (1, 1)


# --- preview ----------------------------------------------------------------------------------


def test_preview_proposes_an_action_and_a_target(client: TestClient, years: Years) -> None:
    copy(years)

    response = years.preview()

    assert response.status_code == 200, response.text
    seven, twelve = response.json()["sections"]
    t7a = next(
        s["id"]
        for s in client.get(
            "/api/v1/sections", headers=years.admin, params={"academic_year_id": years.target["id"]}
        ).json()["items"]
        if s["grade_level_name"] == "Grade 7"
    )
    assert (seven["finalized"], seven["promote_section_id"], seven["retain_section_id"]) == (
        True,
        years.t8a["id"],
        t7a,
    )
    assert [(s["name"], s["outcome"], s["action"], s["reason"]) for s in seven["students"]] == [
        ("Ali", "pass", "promote", None),
        ("Zahra", "conditional", "none", "unresolved"),
        ("Omid", "fail", "retain", None),
    ]  # Wali has withdrawn: not listed
    assert (twelve["last_grade"], twelve["students"][0]["action"]) == (True, "graduate")


# --- apply ------------------------------------------------------------------------------------


def plan(years: Years, client: TestClient) -> list[dict[str, Any]]:
    copy(years)
    preview = years.preview().json()["sections"]
    return [
        {
            "section_id": s["section_id"],
            "promote_section_id": s["promote_section_id"],
            "retain_section_id": s["retain_section_id"],
        }
        for s in preview
    ]


def test_apply_moves_retains_and_graduates(
    client: TestClient, years: Years, db_session: Session
) -> None:
    response = years.apply(plan(years, client))

    assert response.status_code == 200, response.text
    result = response.json()
    assert (result["promoted"], result["retained"], result["graduated"]) == (1, 1, 1)
    assert [u["name"] for u in result["unresolved"]] == ["Zahra"]
    assert years.target_enrollments() == 2
    ali = db_session.get_one(Enrollment, years.ali["id"])
    db_session.refresh(ali)
    assert ali.status == "completed"
    nadia = db_session.get_one(Student, years.nadia["student_id"])
    db_session.refresh(nadia)
    assert nadia.status == "graduated"
    zahra = db_session.get_one(Enrollment, years.zahra["id"])
    db_session.refresh(zahra)
    assert zahra.status == "active"  # unresolved: not moved
    entry = db_session.scalars(select(AuditLog).where(AuditLog.action == "promote")).one()
    assert "1 promoted, 1 retained, 1 graduated" in entry.summary


def test_applying_twice_creates_no_duplicates(client: TestClient, years: Years) -> None:
    sections = plan(years, client)
    years.apply(sections)

    again = years.apply(sections)

    assert again.status_code == 200, again.text
    result = again.json()
    assert (result["promoted"], result["retained"], result["graduated"]) == (0, 0, 0)
    assert sorted((s["name"], s["reason"]) for s in result["skipped"]) == [
        ("Ali", "already_enrolled"),
        ("Nadia", "already_graduated"),
        ("Omid", "already_enrolled"),
    ]
    assert years.target_enrollments() == 2


def test_an_unresolved_student_can_be_moved_by_hand(client: TestClient, years: Years) -> None:
    sections = plan(years, client)

    response = years.apply(
        sections,
        [
            {
                "enrollment_id": years.zahra["id"],
                "action": "promote",
                "target_section_id": years.t8a["id"],
            }
        ],
    )

    assert response.json()["promoted"] == 2
    assert response.json()["unresolved"] == []


def test_a_final_outcome_after_the_retake_counts(client: TestClient, years: Years) -> None:
    years.db.query(AnnualResult).filter(AnnualResult.enrollment_id == years.zahra["id"]).delete()
    years.result(years.zahra, Outcome.CONDITIONAL, FinalOutcome.PASS)

    result = years.apply(plan(years, client)).json()

    assert (result["promoted"], result["unresolved"]) == (2, [])


def test_unfinalised_results_need_an_override(
    client: TestClient, years: Years, db_session: Session
) -> None:
    for r in db_session.scalars(
        select(AnnualResult).where(AnnualResult.section_id == years.s7a["id"])
    ):
        r.finalized_at = None
    db_session.flush()
    sections = plan(years, client)

    blocked = years.apply(sections)
    sections[0]["allow_unfinalised"] = True
    allowed = years.apply(sections)

    assert (blocked.status_code, error_code(blocked)) == (409, "results_not_final")
    assert blocked.json()["error"]["details"]["sections"] == ["Grade 7 A"]
    assert allowed.status_code == 200
    override = db_session.scalars(select(AuditLog).where(AuditLog.action == "override")).one()
    assert override.summary == "Rolled over Grade 7 A although its results are not final"


def test_a_failure_rolls_back_everything(client: TestClient, years: Years) -> None:
    sections = plan(years, client)
    sections[0]["retain_section_id"] = None  # Omid has nowhere to go

    response = years.apply(sections)

    assert response.status_code == 422
    assert (f"students.{years.omid['id']}", "missing_target") in field_codes(response)
    assert years.target_enrollments() == 0


def test_targets_must_be_the_right_grade_of_the_target_year(
    client: TestClient, years: Years
) -> None:
    sections = plan(years, client)
    sections[0]["promote_section_id"] = years.s12a["id"]  # 1405, not 1406
    sections[1]["retain_section_id"] = years.t8a["id"]  # grade 8 for grade 12

    response = years.apply(sections)

    assert field_codes(response) == {
        ("sections.0.promote_section_id", "other_year"),
        ("sections.1.retain_section_id", "wrong_grade"),
    }


def test_the_target_year_must_be_another_year(client: TestClient, years: Years) -> None:
    response = client.post(
        years.url("rollover/preview"),
        headers=years.admin,
        json={"target_year_id": years.source["id"]},
    )

    assert ("target_year_id", "same_year") in field_codes(response)


# --- rule 28 ----------------------------------------------------------------------------------


@pytest.mark.parametrize("role", [Role.ACCOUNTANT, Role.TEACHER])
def test_promotion_needs_its_permission(
    client: TestClient, headers: H, years: Years, role: Role
) -> None:
    body = {"target_year_id": years.target["id"]}
    for action in ("copy-structure", "rollover/preview"):
        assert client.post(years.url(action), headers=headers[role], json=body).status_code == 403
    apply = client.post(
        years.url("rollover/apply"),
        headers=headers[role],
        json={**body, "sections": [{"section_id": years.s7a["id"]}]},
    )
    assert apply.status_code == 403


def test_the_registrar_may_promote(client: TestClient, headers: H, years: Years) -> None:
    response = client.post(
        years.url("rollover/preview"),
        headers=headers[Role.REGISTRAR],
        json={"target_year_id": years.target["id"]},
    )

    assert response.status_code == 200


@pytest.mark.parametrize("action", ["copy-structure", "rollover/preview"])
def test_an_unknown_year_is_404(client: TestClient, years: Years, action: str) -> None:
    response = client.post(
        f"/api/v1/academic-years/9999/{action}",
        headers=years.admin,
        json={"target_year_id": years.target["id"]},
    )

    assert response.status_code == 404


def test_a_failure_while_writing_rolls_back_too(
    client: TestClient, years: Years, monkeypatch: pytest.MonkeyPatch, db_session: Session
) -> None:
    from app.core.errors import Conflict
    from app.modules.promotion import service

    real = service.enroll_promoted
    calls = {"n": 0}

    def fail_on_second(*args: Any, **kwargs: Any) -> Any:
        calls["n"] += 1
        if calls["n"] == 2:
            raise Conflict("Simulated failure.", code="simulated")
        return real(*args, **kwargs)

    monkeypatch.setattr(service, "enroll_promoted", fail_on_second)
    sections = plan(years, client)

    response = years.apply(sections)

    assert response.status_code == 409
    assert years.target_enrollments() == 0  # the first enrollment was rolled back as well
    ali = db_session.get_one(Enrollment, years.ali["id"])
    db_session.refresh(ali)
    assert ali.status == "active"
