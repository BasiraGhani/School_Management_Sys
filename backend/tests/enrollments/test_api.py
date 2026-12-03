"""/enrollments, histories and rosters (P3-02)."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import AuditAction, AuditLog
from app.core.permissions import Role
from tests.academics.helpers import Y1404, Y1405, YEARS, create_year, field_codes
from tests.auth.helpers import error_code
from tests.students.helpers import STUDENTS, admit

H = dict[Role, dict[str, str]]
ENROLL = "/api/v1/enrollments"
TODAY = "2026-03-21"  # inside 1405


class School:
    """1405 (current) and 1404 (closed); grade 7 with boys A (capacity 2), girls B and
    mixed C; grade 8 mixed A; students: three boys and a girl."""

    def __init__(self, client: TestClient, headers: H) -> None:
        admin = headers[Role.ADMIN]
        self.client = client
        self.year = create_year(client, admin, Y1405)
        self.old_year = create_year(client, admin, Y1404)
        g7 = client.post(
            "/api/v1/grade-levels", headers=admin, json={"name": "Grade 7", "level_number": 7}
        ).json()
        g8 = client.post(
            "/api/v1/grade-levels", headers=admin, json={"name": "Grade 8", "level_number": 8}
        ).json()
        self.g7 = g7

        def section(
            grade: dict[str, Any], name: str, gender: str, year: dict[str, Any], **extra: Any
        ) -> dict[str, Any]:
            body = {
                "academic_year_id": year["id"],
                "grade_level_id": grade["id"],
                "name": name,
                "gender": gender,
                **extra,
            }
            response = client.post("/api/v1/sections", headers=admin, json=body)
            assert response.status_code == 201, response.text
            result: dict[str, Any] = response.json()
            return result

        self.boys = section(g7, "A", "boys", self.year, capacity=2)
        self.girls = section(g7, "B", "girls", self.year)
        self.mixed = section(g7, "C", "mixed", self.year)
        self.g8 = section(g8, "A", "mixed", self.year)
        self.old = section(g7, "A", "mixed", self.old_year)
        client.post(f"{YEARS}/{self.old_year['id']}/close", headers=admin)

        w = headers[Role.REGISTRAR]
        self.ali = admit(client, w, first_name="علی", admission_no="003")
        self.hasan = admit(client, w, first_name="حسن", admission_no="001")
        self.karim = admit(client, w, first_name="کریم", admission_no="002")
        self.zahra = admit(client, w, first_name="زهرا", gender="female", admission_no="004")


@pytest.fixture
def school(client: TestClient, headers: H) -> School:
    return School(client, headers)


def enroll(
    client: TestClient, headers: H, student: dict[str, Any], section: dict[str, Any], **extra: Any
) -> Any:
    body = {"student_id": student["id"], "section_id": section["id"], "enrolled_on": TODAY, **extra}
    return client.post(ENROLL, headers=headers[Role.REGISTRAR], json=body)


def audits(db: Session, entity: str) -> list[AuditLog]:
    return list(
        db.scalars(select(AuditLog).where(AuditLog.entity_type == entity).order_by(AuditLog.id))
    )


# --- enroll -----------------------------------------------------------------------------------


def test_enroll_a_student(
    client: TestClient, headers: H, school: School, db_session: Session
) -> None:
    response = enroll(client, headers, school.ali, school.boys)

    assert response.status_code == 201
    body = response.json()
    assert (body["academic_year_name"], body["grade_level_name"], body["section_name"]) == (
        "1405",
        "Grade 7",
        "A",
    )
    assert (body["roll_no"], body["status"], body["enrolled_on"]) == (1, "active", TODAY)
    assert enroll(client, headers, school.hasan, school.boys).json()["roll_no"] == 2
    entry = audits(db_session, "enrollment")[0]
    assert entry.action == AuditAction.CREATE and "over_capacity" not in (entry.changes or {})


def test_one_enrollment_per_student_and_year(
    client: TestClient, headers: H, school: School
) -> None:
    enroll(client, headers, school.ali, school.boys)

    again = enroll(client, headers, school.ali, school.mixed)

    assert again.status_code == 409
    assert error_code(again) == "already_enrolled"


def test_only_an_active_student_is_enrolled(client: TestClient, headers: H, school: School) -> None:
    client.post(
        f"{STUDENTS}/{school.ali['id']}/status",
        headers=headers[Role.REGISTRAR],
        json={"status": "suspended", "date": TODAY, "reason": "x"},
    )

    response = enroll(client, headers, school.ali, school.boys)

    assert response.status_code == 409
    assert error_code(response) == "student_not_active"


def test_a_closed_year_takes_no_enrollments(client: TestClient, headers: H, school: School) -> None:
    response = enroll(client, headers, school.ali, school.old, enrolled_on="2025-06-01")

    assert response.status_code == 409
    assert error_code(response) == "year_closed"


@pytest.mark.parametrize(("student", "section"), [("zahra", "boys"), ("ali", "girls")])
def test_boys_and_girls_sections_reject_the_other_gender(
    client: TestClient, headers: H, school: School, student: str, section: str
) -> None:
    response = enroll(client, headers, getattr(school, student), getattr(school, section))

    assert response.status_code == 409
    assert error_code(response) == "gender_mismatch"


def test_a_full_section_needs_force_and_forcing_is_audited(
    client: TestClient, headers: H, school: School, db_session: Session
) -> None:
    enroll(client, headers, school.ali, school.boys)
    enroll(client, headers, school.hasan, school.boys)

    full = enroll(client, headers, school.karim, school.boys)
    assert full.status_code == 409
    assert error_code(full) == "section_full"
    assert full.json()["error"]["details"] == {"capacity": 2, "enrolled": 2, "adding": 1}

    forced = enroll(client, headers, school.karim, school.boys, force=True)
    assert forced.status_code == 201
    entry = audits(db_session, "enrollment")[-1]
    assert entry.changes is not None and entry.changes["over_capacity"] == [None, True]
    assert "over capacity" in entry.summary
    section = client.get(
        f"/api/v1/sections/{school.boys['id']}", headers=headers[Role.TEACHER]
    ).json()
    assert section["enrolled_count"] == 3


@pytest.mark.parametrize(
    ("change", "status", "code"),
    [
        ({"enrolled_on": "2025-01-01"}, 422, "validation_error"),  # outside 1405
        ({"student_id": 9999}, 422, "validation_error"),
        ({"section_id": 9999}, 422, "validation_error"),
        ({"roll_no": 0}, 422, "validation_error"),
    ],
)
def test_enroll_validation(
    client: TestClient, headers: H, school: School, change: dict[str, Any], status: int, code: str
) -> None:
    response = enroll(client, headers, school.ali, school.mixed, **change)

    assert response.status_code == status
    assert error_code(response) == code


def test_a_taken_roll_number_is_409(client: TestClient, headers: H, school: School) -> None:
    enroll(client, headers, school.ali, school.mixed, roll_no=5)

    response = enroll(client, headers, school.hasan, school.mixed, roll_no=5)

    assert response.status_code == 409
    assert response.json()["error"]["details"]["field"] == "roll_no"


# --- bulk -------------------------------------------------------------------------------------


def test_bulk_enroll_is_all_or_nothing_with_per_student_errors(
    client: TestClient, headers: H, school: School
) -> None:
    enroll(client, headers, school.karim, school.g8)
    body = {
        "section_id": school.mixed["id"],
        "student_ids": [
            school.ali["id"],
            school.karim["id"],
            9999,
            school.ali["id"],
            school.zahra["id"],
        ],
        "enrolled_on": TODAY,
    }

    refused = client.post(f"{ENROLL}/bulk", headers=headers[Role.REGISTRAR], json=body)

    assert refused.status_code == 409
    assert error_code(refused) == "enrollment_rejected"
    assert refused.json()["error"]["details"]["errors"] == [
        {"student_id": school.karim["id"], "code": "already_enrolled"},
        {"student_id": 9999, "code": "not_found"},
        {"student_id": school.ali["id"], "code": "duplicate"},
    ]
    roster = client.get(
        f"/api/v1/sections/{school.mixed['id']}/roster", headers=headers[Role.REGISTRAR]
    ).json()
    assert roster["total"] == 0  # nobody was enrolled

    body["student_ids"] = [school.ali["id"], school.zahra["id"]]
    created = client.post(f"{ENROLL}/bulk", headers=headers[Role.REGISTRAR], json=body)
    assert created.status_code == 201
    assert [(e["student_id"], e["roll_no"]) for e in created.json()] == [
        (school.ali["id"], 1),
        (school.zahra["id"], 2),
    ]


def test_bulk_respects_capacity_unless_forced(
    client: TestClient, headers: H, school: School
) -> None:
    body = {
        "section_id": school.boys["id"],
        "student_ids": [school.ali["id"], school.hasan["id"], school.karim["id"]],
        "enrolled_on": TODAY,
    }

    assert (
        error_code(client.post(f"{ENROLL}/bulk", headers=headers[Role.REGISTRAR], json=body))
        == "section_full"
    )
    body["force"] = True
    assert (
        client.post(f"{ENROLL}/bulk", headers=headers[Role.REGISTRAR], json=body).status_code == 201
    )


# --- update, transfer, withdraw ---------------------------------------------------------------


def test_update_roll_number_and_date(client: TestClient, headers: H, school: School) -> None:
    first = enroll(client, headers, school.ali, school.mixed).json()
    enroll(client, headers, school.hasan, school.mixed)
    url = f"{ENROLL}/{first['id']}"

    assert (
        client.patch(url, headers=headers[Role.REGISTRAR], json={"roll_no": 2}).status_code == 409
    )
    changed = client.patch(
        url, headers=headers[Role.REGISTRAR], json={"roll_no": 7, "enrolled_on": "2026-04-01"}
    )
    assert (changed.json()["roll_no"], changed.json()["enrolled_on"]) == (7, "2026-04-01")
    outside = client.patch(url, headers=headers[Role.REGISTRAR], json={"enrolled_on": "2028-01-01"})
    assert field_codes(outside) == {("enrolled_on", "outside_year")}
    cleared = client.patch(url, headers=headers[Role.REGISTRAR], json={"roll_no": None})
    assert cleared.json()["roll_no"] is None


def test_transfer_keeps_the_enrollment_and_changes_the_section(
    client: TestClient, headers: H, school: School, db_session: Session
) -> None:
    enrollment = enroll(client, headers, school.ali, school.mixed).json()
    enroll(client, headers, school.hasan, school.boys)

    moved = client.post(
        f"{ENROLL}/{enrollment['id']}/transfer",
        headers=headers[Role.REGISTRAR],
        json={"section_id": school.boys["id"]},
    )

    assert moved.status_code == 200
    body = moved.json()
    assert (body["id"], body["section_id"], body["roll_no"]) == (
        enrollment["id"],
        school.boys["id"],
        2,
    )
    entry = audits(db_session, "enrollment")[-1]
    assert entry.changes is not None and entry.changes["section"] == ["Grade 7 C", "Grade 7 A"]


@pytest.mark.parametrize(
    ("target", "status", "code"),
    [
        ("girls", 409, "gender_mismatch"),
        ("mixed", 422, "validation_error"),  # the same section
        ("old", 422, "validation_error"),  # another year
    ],
)
def test_transfer_rules(
    client: TestClient, headers: H, school: School, target: str, status: int, code: str
) -> None:
    enrollment = enroll(client, headers, school.ali, school.mixed).json()

    response = client.post(
        f"{ENROLL}/{enrollment['id']}/transfer",
        headers=headers[Role.REGISTRAR],
        json={"section_id": getattr(school, target)["id"]},
    )

    assert response.status_code == status
    assert error_code(response) == code


def test_transfer_into_a_full_section_needs_force(
    client: TestClient, headers: H, school: School
) -> None:
    enroll(client, headers, school.ali, school.boys)
    enroll(client, headers, school.hasan, school.boys)
    enrollment = enroll(client, headers, school.karim, school.mixed).json()
    url = f"{ENROLL}/{enrollment['id']}/transfer"

    assert (
        error_code(
            client.post(
                url, headers=headers[Role.REGISTRAR], json={"section_id": school.boys["id"]}
            )
        )
        == "section_full"
    )
    forced = client.post(
        url, headers=headers[Role.REGISTRAR], json={"section_id": school.boys["id"], "force": True}
    )
    assert forced.status_code == 200


def test_withdraw_sets_enrollment_and_student_status(
    client: TestClient, headers: H, school: School, db_session: Session
) -> None:
    enrollment = enroll(client, headers, school.ali, school.mixed).json()
    url = f"{ENROLL}/{enrollment['id']}/withdraw"

    early = client.post(
        url, headers=headers[Role.REGISTRAR], json={"date": "2026-03-20", "reason": "x"}
    )
    assert field_codes(early) == {("date", "before_enrolled")}
    missing = client.post(url, headers=headers[Role.REGISTRAR], json={"date": "2026-05-01"})
    assert ("reason", "missing") in field_codes(missing)

    response = client.post(
        url,
        headers=headers[Role.REGISTRAR],
        json={"date": "2026-05-01", "reason": "Moved to Herat"},
    )

    assert response.status_code == 200
    body = response.json()
    assert (body["status"], body["left_on"], body["leave_reason"]) == (
        "withdrawn",
        "2026-05-01",
        "Moved to Herat",
    )
    student = client.get(f"{STUDENTS}/{school.ali['id']}", headers=headers[Role.REGISTRAR]).json()
    assert (student["status"], student["status_date"], student["status_reason"]) == (
        "withdrawn",
        "2026-05-01",
        "Moved to Herat",
    )
    assert {
        e.entity_type for e in audits(db_session, "enrollment") + audits(db_session, "student")
    } == {
        "enrollment",
        "student",
    }
    again = client.post(
        url, headers=headers[Role.REGISTRAR], json={"date": "2026-05-02", "reason": "x"}
    )
    assert error_code(again) == "enrollment_not_active"
    roster = client.get(
        f"/api/v1/sections/{school.mixed['id']}/roster", headers=headers[Role.REGISTRAR]
    ).json()
    assert roster["total"] == 0


# --- history, roster, renumber, students -----------------------------------------------------


def test_history_roster_and_renumber(client: TestClient, headers: H, school: School) -> None:
    for student in (school.ali, school.hasan, school.karim):
        enroll(client, headers, student, school.mixed)
    roster_url = f"/api/v1/sections/{school.mixed['id']}/roster"

    def roster() -> list[tuple[int, str]]:
        body = client.get(roster_url, headers=headers[Role.ACCOUNTANT]).json()
        return [(e["roll_no"], e["admission_no"]) for e in body["items"]]

    assert roster() == [(1, "003"), (2, "001"), (3, "002")]  # in the order they were enrolled
    by_number = client.post(
        f"/api/v1/sections/{school.mixed['id']}/renumber",
        headers=headers[Role.REGISTRAR],
        json={"order_by": "admission_no"},
    )
    assert by_number.json() == {"renumbered": 3}
    assert roster() == [(1, "001"), (2, "002"), (3, "003")]
    client.post(
        f"/api/v1/sections/{school.mixed['id']}/renumber", headers=headers[Role.REGISTRAR], json={}
    )
    assert roster() == [(1, "001"), (2, "003"), (3, "002")]  # by name: حسن, علی, کریم

    history = client.get(
        f"{STUDENTS}/{school.ali['id']}/enrollments", headers=headers[Role.ACCOUNTANT]
    ).json()
    assert [(e["academic_year_name"], e["section_name"]) for e in history["items"]] == [
        ("1405", "C")
    ]


def test_students_gain_filters_and_the_current_enrollment(
    client: TestClient, headers: H, school: School
) -> None:
    enroll(client, headers, school.ali, school.mixed)
    enroll(client, headers, school.zahra, school.g8)

    def numbers(**params: Any) -> list[str]:
        body = client.get(
            STUDENTS, headers=headers[Role.REGISTRAR], params={"sort": "admission_no", **params}
        ).json()
        return [s["admission_no"] for s in body["items"]]

    assert numbers(academic_year_id=school.year["id"]) == ["003", "004"]
    assert numbers(grade_level_id=school.g7["id"]) == ["003"]
    assert numbers(section_id=school.g8["id"]) == ["004"]
    assert numbers(academic_year_id=school.old_year["id"]) == []

    listed = client.get(
        STUDENTS, headers=headers[Role.REGISTRAR], params={"sort": "admission_no"}
    ).json()["items"]
    current = {s["admission_no"]: s["current_enrollment"] for s in listed}
    assert current["001"] is None
    assert current["003"] is not None
    assert (
        current["003"]["grade_level_name"],
        current["003"]["section_name"],
        current["003"]["roll_no"],
    ) == (
        "Grade 7",
        "C",
        1,
    )
    one = client.get(f"{STUDENTS}/{school.ali['id']}", headers=headers[Role.REGISTRAR]).json()
    assert one["current_enrollment"] == current["003"]


def test_a_student_with_an_enrollment_cannot_be_deleted(
    client: TestClient, headers: H, school: School
) -> None:
    enroll(client, headers, school.ali, school.mixed)

    response = client.delete(f"{STUDENTS}/{school.ali['id']}", headers=headers[Role.ADMIN])

    assert response.status_code == 409
    assert error_code(response) == "has_dependents"


# --- rule 28 ----------------------------------------------------------------------------------


@pytest.mark.parametrize("role", [Role.ACCOUNTANT, Role.TEACHER])
def test_writes_need_enrollment_manage(
    client: TestClient, headers: H, school: School, role: Role
) -> None:
    enrollment = enroll(client, headers, school.ali, school.mixed).json()
    w = headers[role]
    body = {"student_id": school.hasan["id"], "section_id": school.mixed["id"]}

    assert client.post(ENROLL, headers=w, json=body).status_code == 403
    assert (
        client.post(
            f"{ENROLL}/bulk", headers=w, json={"section_id": school.mixed["id"], "student_ids": [1]}
        ).status_code
        == 403
    )
    assert (
        client.patch(f"{ENROLL}/{enrollment['id']}", headers=w, json={"roll_no": 3}).status_code
        == 403
    )
    assert (
        client.post(
            f"{ENROLL}/{enrollment['id']}/transfer",
            headers=w,
            json={"section_id": school.boys["id"]},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"{ENROLL}/{enrollment['id']}/withdraw", headers=w, json={"date": TODAY, "reason": "x"}
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/sections/{school.mixed['id']}/renumber", headers=w, json={}
        ).status_code
        == 403
    )


def test_teachers_cannot_read_rosters_yet(client: TestClient, headers: H, school: School) -> None:
    assert (
        client.get(
            f"/api/v1/sections/{school.mixed['id']}/roster", headers=headers[Role.TEACHER]
        ).status_code
        == 403
    )
    assert (
        client.get(
            f"{STUDENTS}/{school.ali['id']}/enrollments", headers=headers[Role.TEACHER]
        ).status_code
        == 403
    )
    assert client.get(f"/api/v1/sections/{school.mixed['id']}/roster").status_code == 401


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("patch", f"{ENROLL}/9999", {"roll_no": 1}),
        ("post", f"{ENROLL}/9999/transfer", {"section_id": 1}),
        ("post", f"{ENROLL}/9999/withdraw", {"date": TODAY, "reason": "x"}),
        ("get", "/api/v1/sections/9999/roster", None),
        ("post", "/api/v1/sections/9999/renumber", {}),
        ("get", f"{STUDENTS}/9999/enrollments", None),
    ],
)
def test_unknown_ids_are_404(
    client: TestClient, headers: H, method: str, path: str, body: Any
) -> None:
    response = client.request(method, path, headers=headers[Role.ADMIN], json=body)

    assert response.status_code == 404
    assert error_code(response) == "not_found"
