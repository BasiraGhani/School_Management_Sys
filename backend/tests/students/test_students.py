"""/students (P3-01)."""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import AuditAction, AuditLog
from app.core.permissions import Role
from app.modules.students.models import Student
from tests.academics.helpers import field_codes
from tests.auth.helpers import bearer, error_code, login
from tests.students.helpers import STUDENTS, admit, student_body

H = dict[Role, dict[str, str]]


def settings_with(client: TestClient, admin: dict[str, str], **changes: Any) -> None:
    current = client.get("/api/v1/settings", headers=admin).json()
    current.pop("logo_url")
    response = client.put("/api/v1/settings", headers=admin, json={**current, **changes})
    assert response.status_code == 200, response.text


# --- create and read --------------------------------------------------------------------------


def test_admit_a_student_with_every_field(
    client: TestClient, headers: H, db_session: Session
) -> None:
    body = student_body(
        first_name="  احمد ",
        last_name="کریمی",
        grandfather_name="رحیم",
        name_en="Ahmad Karimi",
        date_of_birth="2014-05-01",
        place_of_birth="کابل",
        tazkira_no="۱۲۳۴-۵۶۷۸",
        phone="۰۷۰۰ ۱۲۳ ٤٥٦",
        province="کابل",
        district="ناحیه ۵",
        address="سرک دوم",
        previous_school="لیسهٔ امانی",
        notes="  ",
    )

    response = client.post(STUDENTS, headers=headers[Role.REGISTRAR], json=body)

    assert response.status_code == 201
    student = response.json()
    assert student["admission_no"] == "00001"  # default format {seq:05d}
    assert student["first_name"] == "احمد"
    assert student["phone"] == "0700 123 456"  # Latin digits
    assert student["tazkira_no"] == "1234-5678"
    assert student["notes"] is None  # blank → null
    assert (student["status"], student["status_date"], student["guardians"]) == ("active", None, [])
    read = client.get(f"{STUDENTS}/{student['id']}", headers=headers[Role.ACCOUNTANT]).json()
    assert read == student
    entry = db_session.scalars(select(AuditLog).where(AuditLog.entity_type == "student")).one()
    assert entry.action == AuditAction.CREATE


def test_admission_numbers_follow_the_school_format(
    client: TestClient, headers: H, frozen_clock: Callable[[datetime], None]
) -> None:
    frozen_clock(datetime(2026, 3, 21, 4, 0, tzinfo=UTC))  # 1405-01-01 in Kabul
    settings_with(
        client,
        headers[Role.ADMIN],
        number_formats={
            "admission": "ADM-{year}-{seq:03d}",
            "staff": "S-{seq:04d}",
            "invoice": "INV-{year}-{seq:06d}",
            "receipt": "RCP-{year}-{seq:06d}",
        },
    )

    first = admit(client, headers[Role.REGISTRAR])
    second = admit(client, headers[Role.REGISTRAR], first_name="محمد")

    # The calendar is Jalali by default, so {year} is 1405.
    assert (first["admission_no"], second["admission_no"]) == ("ADM-1405-001", "ADM-1405-002")


def test_a_year_in_the_format_restarts_the_count_each_year(
    client: TestClient, headers: H, frozen_clock: Callable[[datetime], None]
) -> None:
    frozen_clock(datetime(2026, 3, 21, 4, 0, tzinfo=UTC))
    settings_with(
        client,
        headers[Role.ADMIN],
        number_formats={
            "admission": "{year}/{seq}",
            "staff": "S-{seq:04d}",
            "invoice": "INV-{year}-{seq:06d}",
            "receipt": "RCP-{year}-{seq:06d}",
        },
    )
    assert admit(client, headers[Role.REGISTRAR])["admission_no"] == "1405/1"

    frozen_clock(datetime(2027, 4, 1, 4, 0, tzinfo=UTC))  # 1406; sign in again at the new time
    registrar = bearer(login(client, "as-registrar").json()["access_token"])

    assert admit(client, registrar)["admission_no"] == "1406/1"


def test_an_explicit_admission_number_is_used_and_then_skipped(
    client: TestClient, headers: H
) -> None:
    given = admit(client, headers[Role.REGISTRAR], admission_no="۰۰۰۰۲")
    generated = [admit(client, headers[Role.REGISTRAR])["admission_no"] for _ in range(2)]

    assert given["admission_no"] == "00002"
    assert generated == ["00001", "00003"]  # 00002 is taken, so it is skipped


def test_a_duplicate_admission_number_is_409(client: TestClient, headers: H) -> None:
    admit(client, headers[Role.REGISTRAR], admission_no="A-1")

    response = client.post(
        STUDENTS, headers=headers[Role.REGISTRAR], json=student_body(admission_no="A-1")
    )

    assert response.status_code == 409
    assert error_code(response) == "duplicate"
    assert response.json()["error"]["details"]["field"] == "admission_no"


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({"date_of_birth": "2099-01-01"}, ("date_of_birth", "in_future")),
        ({"first_name": " "}, ("first_name", "string_too_short")),
        ({"father_name": None}, ("father_name", "string_type")),
        ({"gender": "other"}, ("gender", "enum")),
        ({"phone": "call me"}, ("phone", "string_pattern_mismatch")),
        ({"admission_date": None}, ("admission_date", "date_type")),
        ({"status": "withdrawn"}, ("status", "extra_forbidden")),
        ({"search_text": "x"}, ("search_text", "extra_forbidden")),
    ],
)
def test_create_validation(
    client: TestClient, headers: H, change: dict[str, Any], expected: tuple[str, str]
) -> None:
    response = client.post(STUDENTS, headers=headers[Role.REGISTRAR], json=student_body(**change))

    assert response.status_code == 422
    assert expected in field_codes(response)


def test_date_of_birth_today_is_accepted(client: TestClient, headers: H) -> None:
    assert admit(client, headers[Role.REGISTRAR], date_of_birth="2026-03-21")["date_of_birth"]


# --- search, filters, sort --------------------------------------------------------------------


@pytest.fixture
def three(client: TestClient, headers: H) -> list[dict[str, Any]]:
    w = headers[Role.REGISTRAR]
    return [
        admit(
            client,
            w,
            first_name="علی",
            father_name="کریم",
            admission_no="123",
            phone="0799 555 000",
        ),
        admit(
            client, w, first_name="زهرا", father_name="احمد", gender="female", admission_no="456"
        ),
        admit(
            client,
            w,
            first_name="Bashir",
            father_name="Nabi",
            name_en="Bashir Nabi",
            admission_no="789",
        ),
    ]


@pytest.mark.parametrize(
    ("q", "expected"),
    [
        ("علي", ["123"]),  # Arabic yeh finds Persian yeh
        ("كريم", ["123"]),  # Arabic kaf finds Persian kaf, in the father's name
        ("۱۲۳", ["123"]),  # Persian digits find the admission number
        ("١٢٣", ["123"]),  # Arabic-Indic digits too
        ("۵۵۵", ["123"]),  # part of the phone
        ("bashir", ["789"]),  # case does not matter for Latin
        ("زهرا احمد", ["456"]),  # every word must match
        ("زهرا کریم", []),
        ("%", []),
    ],
)
def test_search_is_tolerant_of_digit_and_letter_variants(
    client: TestClient, headers: H, three: list[dict[str, Any]], q: str, expected: list[str]
) -> None:
    body = client.get(STUDENTS, headers=headers[Role.ACCOUNTANT], params={"q": q}).json()

    assert [s["admission_no"] for s in body["items"]] == expected


def test_filters_and_sorting(client: TestClient, headers: H, three: list[dict[str, Any]]) -> None:
    def numbers(**params: Any) -> list[str]:
        body = client.get(STUDENTS, headers=headers[Role.REGISTRAR], params=params).json()
        return [s["admission_no"] for s in body["items"]]

    assert numbers(gender="female") == ["456"]
    assert numbers(sort="admission_no") == ["123", "456", "789"]
    assert numbers(sort="-admission_no") == ["789", "456", "123"]
    assert numbers() == ["789", "456", "123"]  # by first name: "Bashir" < "زهرا" < "علی"
    client.post(
        f"{STUDENTS}/{three[0]['id']}/status",
        headers=headers[Role.REGISTRAR],
        json={"status": "withdrawn", "date": "2026-03-21", "reason": "Moved"},
    )
    assert numbers(status="withdrawn") == ["123"]
    assert numbers(status="active", sort="admission_no") == ["456", "789"]


def test_search_text_follows_edits(client: TestClient, headers: H, db_session: Session) -> None:
    student = admit(client, headers[Role.REGISTRAR], first_name="علی")

    client.patch(
        f"{STUDENTS}/{student['id']}", headers=headers[Role.REGISTRAR], json={"first_name": "حسن"}
    )

    stored = db_session.get(Student, student["id"])
    assert stored is not None and "حسن" in stored.search_text and "علی" not in stored.search_text
    found = client.get(STUDENTS, headers=headers[Role.REGISTRAR], params={"q": "حسن"}).json()
    assert found["total"] == 1


# --- update -----------------------------------------------------------------------------------


def test_update_a_student(client: TestClient, headers: H, db_session: Session) -> None:
    student = admit(client, headers[Role.REGISTRAR])

    response = client.patch(
        f"{STUDENTS}/{student['id']}",
        headers=headers[Role.REGISTRAR],
        json={"last_name": "کریمی", "phone": "۰۷۰۰۰۰۰۰۰۰", "notes": None},
    )

    assert response.status_code == 200
    assert (response.json()["last_name"], response.json()["phone"]) == ("کریمی", "0700000000")
    entry = db_session.scalars(
        select(AuditLog).where(
            AuditLog.entity_type == "student", AuditLog.action == AuditAction.UPDATE
        )
    ).one()
    assert entry.changes == {"last_name": [None, "کریمی"], "phone": [None, "0700000000"]}


@pytest.mark.parametrize(
    ("change", "status", "code"),
    [
        ({"first_name": None}, 422, "validation_error"),
        ({"admission_date": None}, 422, "validation_error"),
        ({"date_of_birth": "2030-01-01"}, 422, "validation_error"),
        ({"admission_no": "OTHER"}, 409, "duplicate"),
    ],
)
def test_update_rules(
    client: TestClient, headers: H, change: dict[str, Any], status: int, code: str
) -> None:
    admit(client, headers[Role.REGISTRAR], admission_no="OTHER")
    student = admit(client, headers[Role.REGISTRAR])

    response = client.patch(
        f"{STUDENTS}/{student['id']}", headers=headers[Role.REGISTRAR], json=change
    )

    assert response.status_code == status
    assert error_code(response) == code


# --- status -----------------------------------------------------------------------------------


def test_status_changes_need_a_date_and_reason_and_are_audited(
    client: TestClient, headers: H, db_session: Session
) -> None:
    student = admit(client, headers[Role.REGISTRAR])
    url = f"{STUDENTS}/{student['id']}/status"

    missing = client.post(url, headers=headers[Role.REGISTRAR], json={"status": "suspended"})
    assert {("date", "missing"), ("reason", "missing")} <= field_codes(missing)
    blank = client.post(
        url,
        headers=headers[Role.REGISTRAR],
        json={"status": "suspended", "date": "2026-03-21", "reason": " "},
    )
    assert ("reason", "string_too_short") in field_codes(blank)

    response = client.post(
        url,
        headers=headers[Role.REGISTRAR],
        json={"status": "transferred_out", "date": "2026-03-20", "reason": "Family moved to Herat"},
    )

    assert response.status_code == 200
    body = response.json()
    assert (body["status"], body["status_date"], body["status_reason"]) == (
        "transferred_out",
        "2026-03-20",
        "Family moved to Herat",
    )
    entry = db_session.scalars(
        select(AuditLog).where(
            AuditLog.entity_type == "student", AuditLog.action == AuditAction.UPDATE
        )
    ).one()
    assert entry.changes == {
        "status": ["active", "transferred_out"],
        "status_date": [None, "2026-03-20"],
        "status_reason": [None, "Family moved to Herat"],
    }


def test_the_same_status_again_is_refused(client: TestClient, headers: H) -> None:
    student = admit(client, headers[Role.REGISTRAR])

    response = client.post(
        f"{STUDENTS}/{student['id']}/status",
        headers=headers[Role.REGISTRAR],
        json={"status": "active", "date": "2026-03-21", "reason": "x"},
    )

    assert field_codes(response) == {("status", "unchanged")}


# --- delete -----------------------------------------------------------------------------------


def test_only_an_admin_deletes_a_student(
    client: TestClient, headers: H, db_session: Session
) -> None:
    student = admit(client, headers[Role.REGISTRAR])
    url = f"{STUDENTS}/{student['id']}"

    assert client.delete(url, headers=headers[Role.REGISTRAR]).status_code == 403
    assert client.delete(url, headers=headers[Role.ADMIN]).status_code == 204
    assert client.get(url, headers=headers[Role.ADMIN]).status_code == 404
    entry = db_session.scalars(
        select(AuditLog).where(
            AuditLog.entity_type == "student", AuditLog.action == AuditAction.DELETE
        )
    ).one()
    assert entry.entity_id == student["id"]


# --- rule 28 ----------------------------------------------------------------------------------


def test_a_teacher_reads_only_their_own_students(client: TestClient, headers: H) -> None:
    """Since P4-02 teachers hold students:read_own: scoped to their sections (tests/teaching).
    This teacher has no staff record, so no sections: an empty list and 403 for any one."""
    student = admit(client, headers[Role.REGISTRAR])
    teacher = headers[Role.TEACHER]

    listed = client.get(STUDENTS, headers=teacher)
    assert listed.status_code == 200 and listed.json()["total"] == 0
    one = client.get(f"{STUDENTS}/{student['id']}", headers=teacher)
    assert one.status_code == 403 and error_code(one) == "out_of_scope"
    assert client.get(f"{STUDENTS}/{student['id']}/guardians", headers=teacher).status_code == 403


@pytest.mark.parametrize("role", [Role.ACCOUNTANT, Role.TEACHER])
def test_writing_needs_students_write(client: TestClient, headers: H, role: Role) -> None:
    student = admit(client, headers[Role.REGISTRAR])
    url = f"{STUDENTS}/{student['id']}"

    assert client.post(STUDENTS, headers=headers[role], json=student_body()).status_code == 403
    assert client.patch(url, headers=headers[role], json={"notes": "x"}).status_code == 403
    status_body = {"status": "suspended", "date": "2026-03-21", "reason": "x"}
    assert client.post(f"{url}/status", headers=headers[role], json=status_body).status_code == 403
    assert client.delete(url, headers=headers[role]).status_code == 403


def test_signed_out_is_401(client: TestClient) -> None:
    assert client.get(STUDENTS).status_code == 401
    assert client.post(STUDENTS, json=student_body()).status_code == 401


@pytest.mark.parametrize(
    ("method", "suffix", "body"),
    [
        ("get", "", None),
        ("patch", "", {"notes": "x"}),
        ("post", "/status", {"status": "suspended", "date": "2026-03-21", "reason": "x"}),
        ("delete", "", None),
        ("get", "/guardians", None),
        ("get", "/siblings", None),
    ],
)
def test_unknown_student_is_404(
    client: TestClient, headers: H, method: str, suffix: str, body: Any
) -> None:
    response = client.request(
        method, f"{STUDENTS}/9999{suffix}", headers=headers[Role.ADMIN], json=body
    )

    assert response.status_code == 404
    assert error_code(response) == "not_found"
