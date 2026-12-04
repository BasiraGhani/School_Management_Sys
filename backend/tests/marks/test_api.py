"""Mark sheets and marks entry (P6-02)."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import AuditLog
from app.core.permissions import Role
from app.modules.users.models import User
from tests.academics.helpers import Y1405, create_year, field_codes
from tests.auth.helpers import bearer, error_code, login
from tests.factories import _DEFAULT_HASH, DEFAULT_PASSWORD
from tests.students.helpers import admit

H = dict[Role, dict[str, str]]


class School:
    """1405: Grade 7 A and B; curriculum MATH then DARI; Karim (user `karim`) teaches MATH in
    7A, Nasrin teaches DARI in 7A; Ali and Zahra in 7A, Bahar in 7B; an open midterm (40)."""

    def __init__(self, client: TestClient, headers: H) -> None:
        admin = self.admin = headers[Role.ADMIN]
        registrar = headers[Role.REGISTRAR]
        self.client = client
        year = create_year(client, admin, Y1405)
        grade = client.post(
            "/api/v1/grade-levels", headers=admin, json={"name": "Grade 7", "level_number": 7}
        ).json()

        def section(name: str) -> dict[str, Any]:
            body = {
                "academic_year_id": year["id"],
                "grade_level_id": grade["id"],
                "name": name,
                "gender": "mixed",
            }
            result: dict[str, Any] = client.post(
                "/api/v1/sections", headers=admin, json=body
            ).json()
            return result

        self.a, self.b = section("A"), section("B")

        def subject(name: str, code: str) -> dict[str, Any]:
            body = {"name": name, "code": code}
            result: dict[str, Any] = client.post(
                "/api/v1/subjects", headers=admin, json=body
            ).json()
            return result

        self.math, self.dari = subject("Mathematics", "MATH"), subject("Dari", "DARI")
        client.put(
            f"/api/v1/grade-levels/{grade['id']}/subjects",
            headers=admin,
            json=[
                {"subject_id": self.math["id"], "sort_order": 1},
                {"subject_id": self.dari["id"], "sort_order": 2},
            ],
        )

        def teacher(name: str) -> dict[str, Any]:
            body = {"first_name": name, "gender": "male", "staff_type": "teacher"}
            result: dict[str, Any] = client.post("/api/v1/staff", headers=admin, json=body).json()
            return result

        karim, nasrin = teacher("Karim"), teacher("Nasrin")
        client.post(
            f"/api/v1/staff/{karim['id']}/user",
            headers=admin,
            json={"username": "karim", "roles": ["teacher"]},
        )
        client.put(
            f"/api/v1/sections/{self.a['id']}/assignments",
            headers=admin,
            json=[
                {"subject_id": self.math["id"], "staff_id": karim["id"]},
                {"subject_id": self.dari["id"], "staff_id": nasrin["id"]},
            ],
        )

        def enroll(name: str, sec: dict[str, Any]) -> dict[str, Any]:
            student = admit(client, registrar, first_name=name)
            result: dict[str, Any] = client.post(
                "/api/v1/enrollments",
                headers=registrar,
                json={"student_id": student["id"], "section_id": sec["id"]},
            ).json()
            return result

        self.ali, self.zahra = enroll("Ali", self.a), enroll("Zahra", self.a)
        self.bahar = enroll("Bahar", self.b)
        self.exam = client.post(
            "/api/v1/exams",
            headers=admin,
            json={"academic_year_id": year["id"], "name": "Midterm", "kind": "midterm"},
        ).json()
        client.post(f"/api/v1/exams/{self.exam['id']}/open", headers=admin)

    def sheets(self, user: dict[str, str], section: dict[str, Any]) -> Any:
        return self.client.get(
            f"/api/v1/exams/{self.exam['id']}/mark-sheets",
            headers=user,
            params={"section_id": section["id"]},
        )

    def sheet_of(self, subject: dict[str, Any]) -> dict[str, Any]:
        """The 7A sheet of `subject` (created through the admin's listing)."""
        listed = self.sheets(self.admin, self.a).json()["sheets"]
        result: dict[str, Any] = next(s for s in listed if s["subject_id"] == subject["id"])
        return result

    def enter(self, user: dict[str, str], sheet: dict[str, Any], *marks: dict[str, Any]) -> Any:
        return self.client.put(
            f"/api/v1/mark-sheets/{sheet['id']}/marks", headers=user, json=list(marks)
        )

    def post(
        self, user: dict[str, str], sheet: dict[str, Any], action: str, body: Any = None
    ) -> Any:
        return self.client.post(
            f"/api/v1/mark-sheets/{sheet['id']}/{action}", headers=user, json=body
        )


@pytest.fixture
def school(client: TestClient, headers: H) -> School:
    return School(client, headers)


@pytest.fixture
def karim(client: TestClient, db_session: Session, school: School) -> dict[str, str]:
    user = db_session.scalars(select(User).where(User.username == "karim")).one()
    user.password_hash, user.must_change_password = _DEFAULT_HASH, False
    db_session.flush()
    return bearer(login(client, "karim", DEFAULT_PASSWORD).json()["access_token"])


def mark(
    enrollment: dict[str, Any], value: int | None = None, absent: bool = False
) -> dict[str, Any]:
    return {"enrollment_id": enrollment["id"], "marks_obtained": value, "is_absent": absent}


# --- the sheets of a section ------------------------------------------------------------------


def test_sheets_are_created_on_first_access_one_per_subject(
    client: TestClient, school: School, db_session: Session
) -> None:
    first = school.sheets(school.admin, school.a)
    second = school.sheets(school.admin, school.a)

    assert first.status_code == 200, first.text
    rows = first.json()["sheets"]
    assert [(s["subject_code"], s["status"], s["entered"], s["total"]) for s in rows] == [
        ("MATH", "draft", 0, 2),
        ("DARI", "draft", 0, 2),
    ]
    assert [s["id"] for s in second.json()["sheets"]] == [s["id"] for s in rows]
    created = db_session.scalars(
        select(AuditLog).where(AuditLog.entity_type == "mark_sheet", AuditLog.action == "create")
    ).all()
    assert len(created) == 1


def test_counts_show_marks_entered(client: TestClient, school: School) -> None:
    math = school.sheet_of(school.math)
    school.enter(school.admin, math, mark(school.ali, 30), mark(school.zahra, absent=True))

    rows = school.sheets(school.admin, school.a).json()["sheets"]

    assert [(s["subject_code"], s["entered"]) for s in rows] == [("MATH", 2), ("DARI", 0)]


def test_a_teacher_sees_only_their_subjects(
    client: TestClient, school: School, karim: dict[str, str]
) -> None:
    mine = school.sheets(karim, school.a)
    other = school.sheets(karim, school.b)

    assert [s["subject_code"] for s in mine.json()["sheets"]] == ["MATH"]
    assert (other.status_code, error_code(other)) == (403, "out_of_scope")


# --- one sheet --------------------------------------------------------------------------------


def test_enter_and_read_back_marks(client: TestClient, school: School) -> None:
    math = school.sheet_of(school.math)

    response = school.enter(
        school.admin, math, mark(school.ali, 35), mark(school.zahra, absent=True)
    )

    assert response.status_code == 200, response.text
    sheet = response.json()
    assert (sheet["max_marks"], sheet["exam_status"], sheet["status"]) == (40, "open", "draft")
    assert [(r["first_name"], r["marks_obtained"], r["is_absent"]) for r in sheet["rows"]] == [
        ("Ali", 35, False),
        ("Zahra", None, True),
    ]
    cleared = school.enter(school.admin, math, mark(school.ali))
    assert cleared.json()["rows"][0]["marks_obtained"] is None


@pytest.mark.parametrize(
    ("entry", "expected"),
    [
        ({"marks_obtained": 41}, ("0.marks_obtained", "out_of_range")),
        ({"marks_obtained": -1}, ("0.marks_obtained", "out_of_range")),
        ({"marks_obtained": 20, "is_absent": True}, ("0.is_absent", "absent_with_marks")),
    ],
)
def test_bad_marks_are_refused(
    client: TestClient, school: School, entry: dict[str, Any], expected: tuple[str, str]
) -> None:
    math = school.sheet_of(school.math)

    response = school.enter(
        school.admin, math, {"enrollment_id": school.ali["id"], **entry}, mark(school.zahra, 10)
    )

    assert response.status_code == 422
    assert expected in field_codes(response)
    assert response.json()["error"]["details"]["max_marks"] == 40
    rows = client.get(f"/api/v1/mark-sheets/{math['id']}", headers=school.admin).json()["rows"]
    assert all(r["marks_obtained"] is None for r in rows)  # nothing saved


def test_students_not_in_the_section_or_twice_are_refused(
    client: TestClient, school: School
) -> None:
    math = school.sheet_of(school.math)

    response = school.enter(
        school.admin, math, mark(school.bahar, 10), mark(school.ali, 10), mark(school.ali, 12)
    )

    assert field_codes(response) == {
        ("0.enrollment_id", "not_in_section"),
        ("2.enrollment_id", "duplicate"),
    }


@pytest.mark.parametrize("state", ["draft", "closed"])
def test_marks_change_only_while_the_exam_is_open(
    client: TestClient, school: School, state: str
) -> None:
    math = school.sheet_of(school.math)
    if state == "closed":
        client.post(f"/api/v1/exams/{school.exam['id']}/close", headers=school.admin)
    else:
        exam = client.post(
            "/api/v1/exams",
            headers=school.admin,
            json={
                "academic_year_id": school.exam["academic_year_id"],
                "name": "Final",
                "kind": "final",
            },
        ).json()
        listed = client.get(
            f"/api/v1/exams/{exam['id']}/mark-sheets",
            headers=school.admin,
            params={"section_id": school.a["id"]},
        ).json()
        math = listed["sheets"][0]

    response = school.enter(school.admin, math, mark(school.ali, 10))

    assert (response.status_code, error_code(response)) == (409, "exam_not_open")


def test_max_marks_is_fixed_once_marks_exist(client: TestClient, school: School) -> None:
    math = school.sheet_of(school.math)
    exam = f"/api/v1/exams/{school.exam['id']}"
    assert client.patch(exam, headers=school.admin, json={"max_marks": 45}).status_code == 200

    school.enter(school.admin, math, mark(school.ali, 30))
    response = client.patch(exam, headers=school.admin, json={"max_marks": 50})

    assert (response.status_code, error_code(response)) == (409, "marks_exist")


# --- teachers ---------------------------------------------------------------------------------


def test_a_teacher_cannot_reach_a_subject_they_do_not_teach(
    client: TestClient, school: School, karim: dict[str, str]
) -> None:
    dari = school.sheet_of(school.dari)

    read = client.get(f"/api/v1/mark-sheets/{dari['id']}", headers=karim)
    write = school.enter(karim, dari, mark(school.ali, 10))
    submit = school.post(karim, dari, "submit")

    for response in (read, write, submit):
        assert (response.status_code, error_code(response)) == (403, "out_of_scope")


def test_a_teacher_enters_and_submits_their_sheet(
    client: TestClient, school: School, karim: dict[str, str]
) -> None:
    math = school.sheet_of(school.math)

    assert school.enter(karim, math, mark(school.ali, 33)).status_code == 200
    missing = school.post(karim, math, "submit")
    assert missing.status_code == 422
    assert ("marks", "missing") in field_codes(missing)
    assert [m["name"] for m in missing.json()["error"]["details"]["missing"]] == ["Zahra"]

    school.enter(karim, math, mark(school.zahra, absent=True))
    submitted = school.post(karim, math, "submit")

    assert submitted.status_code == 200
    assert (submitted.json()["status"], submitted.json()["submitted_by"]) == ("submitted", "Karim")
    late = school.enter(karim, math, mark(school.ali, 34))
    assert (late.status_code, error_code(late)) == (409, "sheet_submitted")
    # The office (marks:lock) may still correct a submitted sheet.
    assert school.enter(school.admin, math, mark(school.ali, 34)).status_code == 200


# --- lock and unlock --------------------------------------------------------------------------


def submitted_math(school: School) -> dict[str, Any]:
    math = school.sheet_of(school.math)
    school.enter(school.admin, math, mark(school.ali, 30), mark(school.zahra, 25))
    school.post(school.admin, math, "submit")
    return math


def test_lock_and_unlock_are_audited_with_the_reason(
    client: TestClient, school: School, db_session: Session
) -> None:
    math = submitted_math(school)

    locked = school.post(school.admin, math, "lock", {"reason": "Checked by the head"})
    assert locked.json()["status"] == "locked"
    assert locked.json()["locked_by"] is not None
    blocked = school.enter(school.admin, math, mark(school.ali, 31))
    assert (blocked.status_code, error_code(blocked)) == (409, "sheet_locked")

    no_reason = school.post(school.admin, math, "unlock", {})
    blank = school.post(school.admin, math, "unlock", {"reason": "  "})
    unlocked = school.post(school.admin, math, "unlock", {"reason": "Ali's paper was re-marked"})

    assert (no_reason.status_code, blank.status_code) == (422, 422)
    assert unlocked.status_code == 200
    assert (unlocked.json()["status"], unlocked.json()["locked_by"]) == ("draft", None)
    entries = db_session.scalars(
        select(AuditLog)
        .where(AuditLog.entity_type == "mark_sheet", AuditLog.action.in_(["lock", "unlock"]))
        .order_by(AuditLog.id)
    ).all()
    assert [e.summary.split(": ")[-1] for e in entries] == [
        "Checked by the head",
        "Ali's paper was re-marked",
    ]
    assert entries[1].changes is not None
    assert entries[1].changes["reason"] == [None, "Ali's paper was re-marked"]


def test_the_status_moves_one_way(client: TestClient, school: School) -> None:
    math = school.sheet_of(school.math)

    assert error_code(school.post(school.admin, math, "lock")) == "invalid_transition"
    assert (
        error_code(school.post(school.admin, math, "unlock", {"reason": "x"}))
        == "invalid_transition"
    )
    submitted_math(school)
    assert error_code(school.post(school.admin, math, "submit")) == "invalid_transition"


def test_teachers_cannot_lock_or_unlock(
    client: TestClient, school: School, karim: dict[str, str]
) -> None:
    math = submitted_math(school)

    assert school.post(karim, math, "lock").status_code == 403
    assert school.post(karim, math, "unlock", {"reason": "x"}).status_code == 403


# --- rule 28 ----------------------------------------------------------------------------------


@pytest.mark.parametrize("role", [Role.REGISTRAR, Role.ACCOUNTANT])
def test_marks_need_marks_permissions(
    client: TestClient, headers: H, school: School, role: Role
) -> None:
    math = school.sheet_of(school.math)
    user = headers[role]

    assert school.sheets(user, school.a).status_code == 403
    assert client.get(f"/api/v1/mark-sheets/{math['id']}", headers=user).status_code == 403
    assert school.enter(user, math, mark(school.ali, 10)).status_code == 403
    assert school.post(user, math, "submit").status_code == 403


def test_a_teacher_without_a_staff_record_reaches_nothing(
    client: TestClient, headers: H, school: School
) -> None:
    assert error_code(school.sheets(headers[Role.TEACHER], school.a)) == "out_of_scope"


def test_section_id_is_required_and_must_be_of_the_exam_year(
    client: TestClient, school: School
) -> None:
    url = f"/api/v1/exams/{school.exam['id']}/mark-sheets"
    assert client.get(url, headers=school.admin).status_code == 422
    from tests.academics.helpers import Y1404

    old = create_year(client, school.admin, Y1404)
    grade_id = school.a["grade_level_id"]
    other = client.post(
        "/api/v1/sections",
        headers=school.admin,
        json={
            "academic_year_id": old["id"],
            "grade_level_id": grade_id,
            "name": "A",
            "gender": "mixed",
        },
    ).json()
    response = client.get(url, headers=school.admin, params={"section_id": other["id"]})
    assert ("section_id", "other_year") in field_codes(response)


def test_bad_bodies_are_422(client: TestClient, school: School) -> None:
    math = school.sheet_of(school.math)

    response = client.put(
        f"/api/v1/mark-sheets/{math['id']}/marks",
        headers=school.admin,
        json=[{"enrollment_id": school.ali["id"], "marks_obtained": "ten"}],
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("get", "/api/v1/mark-sheets/9999", None),
        ("put", "/api/v1/mark-sheets/9999/marks", []),
        ("post", "/api/v1/mark-sheets/9999/submit", None),
        ("post", "/api/v1/mark-sheets/9999/lock", None),
        ("post", "/api/v1/mark-sheets/9999/unlock", {"reason": "x"}),
        ("get", "/api/v1/exams/9999/mark-sheets?section_id=1", None),
    ],
)
def test_unknown_ids_are_404(
    client: TestClient, school: School, method: str, path: str, body: Any
) -> None:
    response = client.request(method, path, headers=school.admin, json=body)

    assert response.status_code == 404
    assert error_code(response) == "not_found"
