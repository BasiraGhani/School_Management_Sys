"""Class teachers, teaching assignments and teacher scope (P4-02)."""

import io
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy.orm import Session

from app.core.permissions import Role
from tests.academics.helpers import Y1404, Y1405, YEARS, create_year, field_codes
from tests.auth.helpers import bearer, error_code, login
from tests.factories import make_user
from tests.students.helpers import STUDENTS, admit

H = dict[Role, dict[str, str]]


class School:
    """1405 (current): Grade 7 with sections A and B; curriculum MATH and DARI; teachers
    Karim (linked to user `karim`) and Nasrin; Ali enrolled in 7A, Zahra in 7B."""

    def __init__(self, client: TestClient, headers: H, db: Session) -> None:
        admin = headers[Role.ADMIN]
        self.client, self.admin = client, admin
        self.year = create_year(client, admin, Y1405)
        grade = client.post(
            "/api/v1/grade-levels", headers=admin, json={"name": "Grade 7", "level_number": 7}
        ).json()
        self.grade = grade

        def section(name: str, year: dict[str, Any]) -> dict[str, Any]:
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

        self.a, self.b = section("A", self.year), section("B", self.year)
        self.math = client.post(
            "/api/v1/subjects", headers=admin, json={"name": "Mathematics", "code": "MATH"}
        ).json()
        self.dari = client.post(
            "/api/v1/subjects", headers=admin, json={"name": "Dari", "code": "DARI"}
        ).json()
        self.art = client.post(
            "/api/v1/subjects", headers=admin, json={"name": "Art", "code": "ART"}
        ).json()
        client.put(
            f"/api/v1/grade-levels/{grade['id']}/subjects",
            headers=admin,
            json=[
                {"subject_id": self.math["id"], "sort_order": 1},
                {"subject_id": self.dari["id"], "sort_order": 2},
            ],
        )

        def staff(first: str, **extra: Any) -> dict[str, Any]:
            body = {"first_name": first, "gender": "male", "staff_type": "teacher", **extra}
            result: dict[str, Any] = client.post("/api/v1/staff", headers=admin, json=body).json()
            return result

        self.karim = staff("Karim")
        self.nasrin = staff("Nasrin", gender="female")
        self.clerk = staff("Clerk", staff_type="administrative")
        created = client.post(
            f"/api/v1/staff/{self.karim['id']}/user",
            headers=admin,
            json={"username": "karim", "roles": ["teacher"]},
        ).json()
        self.karim_user = created["user"]
        w = headers[Role.REGISTRAR]
        self.ali = admit(
            client,
            w,
            first_name="علی",
            tazkira_no="1234",
            guardians=[
                {
                    "guardian": {"full_name": "کریم", "phone": "0700 111 222", "tazkira_no": "99"},
                    "relation": "father",
                }
            ],
        )
        self.zahra = admit(client, w, first_name="زهرا", gender="female")
        for student, sec in ((self.ali, self.a), (self.zahra, self.b)):
            client.post(
                "/api/v1/enrollments",
                headers=headers[Role.REGISTRAR],
                json={"student_id": student["id"], "section_id": sec["id"]},
            )

    def assign(
        self, section: dict[str, Any], items: list[tuple[dict[str, Any], dict[str, Any]]]
    ) -> Any:
        body = [
            {"subject_id": subject["id"], "staff_id": teacher["id"]} for subject, teacher in items
        ]
        return self.client.put(
            f"/api/v1/sections/{section['id']}/assignments", headers=self.admin, json=body
        )


@pytest.fixture
def school(client: TestClient, headers: H, db_session: Session) -> School:
    return School(client, headers, db_session)


@pytest.fixture
def teacher(client: TestClient, db_session: Session, school: School) -> dict[str, str]:
    """Karim's headers: the account made for his staff record through the API, given the
    factory password so the test can sign in without changing it first."""
    from sqlalchemy import select

    from app.modules.users.models import User

    user = db_session.scalars(select(User).where(User.username == "karim")).one()
    user.must_change_password = False
    db_session.flush()
    from tests.factories import _DEFAULT_HASH, DEFAULT_PASSWORD

    user.password_hash = _DEFAULT_HASH
    db_session.flush()
    return bearer(login(client, "karim", DEFAULT_PASSWORD).json()["access_token"])


# --- assignments and class teacher ------------------------------------------------------------


def test_assignments_are_replaced_whole_and_listed(
    client: TestClient, headers: H, school: School
) -> None:
    response = school.assign(school.a, [(school.math, school.karim), (school.dari, school.nasrin)])

    assert response.status_code == 200
    assert [(a["subject_code"], a["staff_name"]) for a in response.json()] == [
        ("DARI", "Nasrin"),
        ("MATH", "Karim"),
    ]
    listed = client.get(
        f"/api/v1/sections/{school.a['id']}/assignments", headers=headers[Role.TEACHER]
    ).json()
    assert listed["total"] == 2
    again = school.assign(school.a, [(school.math, school.nasrin)])
    assert [(a["subject_code"], a["staff_name"]) for a in again.json()] == [("MATH", "Nasrin")]


@pytest.mark.parametrize(
    ("case", "expected"),
    [
        ("not_in_curriculum", {("0.subject_id", "not_in_curriculum")}),
        ("duplicate", {("1.subject_id", "duplicate")}),
        ("not_a_teacher", {("0.staff_id", "not_a_teacher")}),
        ("unknown_staff", {("0.staff_id", "not_found")}),
    ],
)
def test_assignments_need_curriculum_subjects_and_active_teachers(
    client: TestClient, headers: H, school: School, case: str, expected: set[tuple[str, str]]
) -> None:
    school.assign(school.a, [(school.dari, school.nasrin)])
    items = {
        "not_in_curriculum": [{"subject_id": school.art["id"], "staff_id": school.karim["id"]}],
        "duplicate": [
            {"subject_id": school.math["id"], "staff_id": school.karim["id"]},
            {"subject_id": school.math["id"], "staff_id": school.nasrin["id"]},
        ],
        "not_a_teacher": [{"subject_id": school.math["id"], "staff_id": school.clerk["id"]}],
        "unknown_staff": [{"subject_id": school.math["id"], "staff_id": 9999}],
    }[case]

    response = client.put(
        f"/api/v1/sections/{school.a['id']}/assignments", headers=headers[Role.ADMIN], json=items
    )

    assert response.status_code == 422
    assert field_codes(response) == expected
    unchanged = client.get(
        f"/api/v1/sections/{school.a['id']}/assignments", headers=headers[Role.ADMIN]
    ).json()
    assert [a["subject_code"] for a in unchanged["items"]] == ["DARI"]


def test_a_teacher_on_leave_cannot_be_assigned(
    client: TestClient, headers: H, school: School
) -> None:
    client.post(
        f"/api/v1/staff/{school.nasrin['id']}/status",
        headers=headers[Role.ADMIN],
        json={"status": "on_leave"},
    )

    response = school.assign(school.a, [(school.math, school.nasrin)])

    assert field_codes(response) == {("0.staff_id", "not_active")}


def test_class_teacher(client: TestClient, headers: H, school: School) -> None:
    url = f"/api/v1/sections/{school.a['id']}/class-teacher"

    response = client.put(
        url, headers=headers[Role.REGISTRAR], json={"staff_id": school.karim["id"]}
    )

    assert response.status_code == 200
    assert (response.json()["class_teacher_id"], response.json()["class_teacher_name"]) == (
        school.karim["id"],
        "Karim",
    )
    assert field_codes(
        client.put(url, headers=headers[Role.ADMIN], json={"staff_id": school.clerk["id"]})
    ) == {("staff_id", "not_a_teacher")}
    cleared = client.put(url, headers=headers[Role.ADMIN], json={"staff_id": None})
    assert cleared.json()["class_teacher_id"] is None


def test_nothing_changes_in_a_closed_year(client: TestClient, headers: H, school: School) -> None:
    old = create_year(client, headers[Role.ADMIN], Y1404)
    section = client.post(
        "/api/v1/sections",
        headers=headers[Role.ADMIN],
        json={
            "academic_year_id": old["id"],
            "grade_level_id": school.grade["id"],
            "name": "A",
            "gender": "mixed",
        },
    ).json()
    client.post(f"{YEARS}/{old['id']}/close", headers=headers[Role.ADMIN])

    assert error_code(school.assign(section, [(school.math, school.karim)])) == "year_closed"
    teacher_response = client.put(
        f"/api/v1/sections/{section['id']}/class-teacher",
        headers=headers[Role.ADMIN],
        json={"staff_id": school.karim["id"]},
    )
    assert error_code(teacher_response) == "year_closed"


def test_assignment_writes_need_academics_manage(
    client: TestClient, headers: H, school: School
) -> None:
    for role in (Role.TEACHER, Role.ACCOUNTANT):
        assert (
            client.put(
                f"/api/v1/sections/{school.a['id']}/assignments", headers=headers[role], json=[]
            ).status_code
            == 403
        )
        assert (
            client.put(
                f"/api/v1/sections/{school.a['id']}/class-teacher",
                headers=headers[role],
                json={"staff_id": None},
            ).status_code
            == 403
        )
    assert (
        client.get("/api/v1/sections/9999/assignments", headers=headers[Role.ADMIN]).status_code
        == 404
    )


# --- my teaching and scope --------------------------------------------------------------------


def test_my_teaching(client: TestClient, school: School, teacher: dict[str, str]) -> None:
    school.assign(school.a, [(school.math, school.karim)])
    client.put(
        f"/api/v1/sections/{school.b['id']}/class-teacher",
        headers=school.admin,
        json={"staff_id": school.karim["id"]},
    )

    mine = client.get("/api/v1/me/teaching", headers=teacher).json()

    assert mine["staff_id"] == school.karim["id"]
    assert [
        (s["section_name"], s["is_class_teacher"], [x["code"] for x in s["subjects"]])
        for s in mine["sections"]
    ] == [
        ("A", False, ["MATH"]),
        ("B", True, []),
    ]


def test_a_teacher_sees_only_students_of_their_sections(
    client: TestClient, school: School, teacher: dict[str, str]
) -> None:
    school.assign(school.a, [(school.math, school.karim)])

    listed = client.get(STUDENTS, headers=teacher).json()
    assert [s["first_name"] for s in listed["items"]] == ["علی"]
    one = client.get(f"{STUDENTS}/{school.ali['id']}", headers=teacher)
    assert one.status_code == 200
    assert "tazkira_no" not in one.json()
    assert one.json()["guardians"] == [
        {
            "guardian_id": one.json()["guardians"][0]["guardian_id"],
            "full_name": "کریم",
            "phone": "0700 111 222",
            "phone_alt": None,
            "relation": "father",
            "is_primary": True,
        }
    ]
    other = client.get(f"{STUDENTS}/{school.zahra['id']}", headers=teacher)
    assert other.status_code == 403
    assert error_code(other) == "out_of_scope"
    assert (
        error_code(client.get(f"/api/v1/sections/{school.b['id']}/roster", headers=teacher))
        == "out_of_scope"
    )
    roster = client.get(f"/api/v1/sections/{school.a['id']}/roster", headers=teacher).json()
    assert [e["first_name"] for e in roster["items"]] == ["علی"]
    # Documents, siblings and history stay with students:read.
    assert (
        client.get(f"{STUDENTS}/{school.ali['id']}/documents", headers=teacher).status_code == 403
    )


def test_a_teacher_sees_the_photo_of_their_students_only(
    client: TestClient, headers: H, school: School, teacher: dict[str, str]
) -> None:
    school.assign(school.a, [(school.math, school.karim)])
    out = io.BytesIO()
    Image.new("RGB", (100, 100)).save(out, format="PNG")
    for student in (school.ali, school.zahra):
        client.post(
            f"{STUDENTS}/{student['id']}/photo",
            headers=headers[Role.REGISTRAR],
            files={"file": ("p.png", out.getvalue(), "image/png")},
        )

    assert client.get(f"{STUDENTS}/{school.ali['id']}/photo", headers=teacher).status_code == 200
    assert (
        error_code(client.get(f"{STUDENTS}/{school.zahra['id']}/photo", headers=teacher))
        == "out_of_scope"
    )


def test_a_class_teacher_sees_their_class(
    client: TestClient, school: School, teacher: dict[str, str]
) -> None:
    client.put(
        f"/api/v1/sections/{school.b['id']}/class-teacher",
        headers=school.admin,
        json={"staff_id": school.karim["id"]},
    )

    listed = client.get(STUDENTS, headers=teacher).json()

    assert [s["first_name"] for s in listed["items"]] == ["زهرا"]


def test_a_teacher_who_is_also_registrar_is_not_restricted(
    client: TestClient, db_session: Session, school: School
) -> None:
    make_user(db_session, username="both", roles=[Role.TEACHER, Role.REGISTRAR])
    both = bearer(login(client, "both").json()["access_token"])

    listed = client.get(STUDENTS, headers=both).json()
    one = client.get(f"{STUDENTS}/{school.zahra['id']}", headers=both)

    assert listed["total"] == 2
    assert one.status_code == 200 and "tazkira_no" in one.json()


def test_a_teacher_without_a_staff_record_has_an_empty_scope(
    client: TestClient, headers: H, school: School
) -> None:
    teacher = headers[Role.TEACHER]  # a factory user with the teacher role and no staff record

    listed = client.get(STUDENTS, headers=teacher)
    mine = client.get("/api/v1/me/teaching", headers=teacher)

    assert listed.status_code == 200 and listed.json()["total"] == 0
    assert mine.json() == {"academic_year_id": school.year["id"], "staff_id": None, "sections": []}
    assert (
        error_code(client.get(f"{STUDENTS}/{school.ali['id']}", headers=teacher)) == "out_of_scope"
    )


# --- staff who leave --------------------------------------------------------------------------


def test_a_teacher_who_still_teaches_cannot_leave(
    client: TestClient, headers: H, school: School
) -> None:
    school.assign(school.a, [(school.math, school.karim)])
    url = f"/api/v1/staff/{school.karim['id']}/status"

    refused = client.post(url, headers=headers[Role.ADMIN], json={"status": "left"})

    assert refused.status_code == 409
    assert error_code(refused) == "still_teaching"
    school.assign(school.a, [])
    client.put(
        f"/api/v1/sections/{school.b['id']}/class-teacher",
        headers=headers[Role.ADMIN],
        json={"staff_id": school.karim["id"]},
    )
    assert (
        error_code(client.post(url, headers=headers[Role.ADMIN], json={"status": "left"}))
        == "still_teaching"
    )
    client.put(
        f"/api/v1/sections/{school.b['id']}/class-teacher",
        headers=headers[Role.ADMIN],
        json={"staff_id": None},
    )
    assert (
        client.post(url, headers=headers[Role.ADMIN], json={"status": "left"}).json()["status"]
        == "left"
    )


def test_teacher_sheet_pairs(client: TestClient, db_session: Session, school: School) -> None:
    """The (section, subject) pairs a teacher may enter marks for (used from Phase 6)."""
    from sqlalchemy import select

    from app.core.scope import teacher_sheet_pairs
    from app.modules.users.models import User

    school.assign(school.a, [(school.math, school.karim), (school.dari, school.nasrin)])
    school.assign(school.b, [(school.dari, school.karim)])
    karim = db_session.scalars(select(User).where(User.username == "karim")).one()
    nobody = db_session.scalars(select(User).where(User.username == "as-teacher")).one()

    assert teacher_sheet_pairs(db_session, karim, None) == {
        (school.a["id"], school.math["id"]),
        (school.b["id"], school.dari["id"]),
    }
    assert teacher_sheet_pairs(db_session, nobody, None) == set()
