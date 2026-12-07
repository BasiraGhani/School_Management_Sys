"""Student import and export (P3-06)."""

import io
import time
from datetime import date, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.audit import AuditAction, AuditLog
from app.core.permissions import Role
from app.modules.enrollments.models import Enrollment
from app.modules.students.models import Guardian, Student
from tests.academics.helpers import Y1404, Y1405, YEARS, create_year, field_codes
from tests.auth.helpers import bearer, error_code, login
from tests.students.helpers import STUDENTS, admit

H = dict[Role, dict[str, str]]
IMPORT = f"{STUDENTS}/import"
HEADER = [
    "first_name",
    "father_name",
    "gender",
    "date_of_birth",
    "phone",
    "guardian_name",
    "guardian_relation",
    "guardian_phone",
    "grade",
    "section",
]


def xlsx(rows: list[list[Any]], header: list[str] = HEADER) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet.append(header)
    for row in rows:
        sheet.append(row)
    out = io.BytesIO()
    workbook.save(out)
    return out.getvalue()


def csv_bytes(rows: list[list[str]], header: list[str] = HEADER) -> bytes:
    lines = [",".join(header)] + [",".join(r) for r in rows]
    return ("﻿" + "\n".join(lines) + "\n").encode("utf-8")


def send(
    client: TestClient,
    headers: dict[str, str],
    data: bytes,
    *,
    name: str = "students.xlsx",
    **params: Any,
) -> Any:
    return client.post(
        IMPORT,
        headers=headers,
        params=params,
        files={"file": (name, data, "application/octet-stream")},
    )


def count(db: Session, model: Any) -> int:
    return db.scalar(select(func.count()).select_from(model)) or 0


@pytest.fixture
def school(client: TestClient, headers: H) -> dict[str, Any]:
    """1405 (current) with Grade 7: A (boys, capacity 1) and B (mixed)."""
    admin = headers[Role.ADMIN]
    year = create_year(client, admin, Y1405)
    grade = client.post(
        "/api/v1/grade-levels", headers=admin, json={"name": "Grade 7", "level_number": 7}
    ).json()
    a = client.post(
        "/api/v1/sections",
        headers=admin,
        json={
            "academic_year_id": year["id"],
            "grade_level_id": grade["id"],
            "name": "A",
            "gender": "boys",
            "capacity": 1,
        },
    ).json()
    b = client.post(
        "/api/v1/sections",
        headers=admin,
        json={
            "academic_year_id": year["id"],
            "grade_level_id": grade["id"],
            "name": "B",
            "gender": "mixed",
        },
    ).json()
    return {"year": year, "a": a, "b": b}


GOOD = [
    [
        "علی",
        "کریم",
        "male",
        "2014-05-01",
        "0700 111 222",
        "کریم احمدی",
        "father",
        "0799 000 111",
        "Grade 7",
        "A",
    ],
    ["زهرا", "کریم", "female", "2015-02-10", "", "کریم احمدی", "father", "0799 000 111", "7", "B"],
    ["Bashir", "Nabi", "boy", "", "", "", "", "", "", ""],
]


# --- template ---------------------------------------------------------------------------------


def test_the_template_has_the_columns_an_example_and_instructions(
    client: TestClient, headers: H
) -> None:
    response = client.get(f"{IMPORT}/template", headers=headers[Role.ACCOUNTANT])

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/vnd.openxmlformats")
    workbook = load_workbook(io.BytesIO(response.content))
    rows = list(workbook["students"].iter_rows(values_only=True))
    assert rows[0][:3] == ("admission_no", "first_name", "last_name")
    assert "guardian_phone" in rows[0] and "section" in rows[0]
    assert rows[1][1] == "احمد"
    assert workbook["instructions"]["A1"].value


# --- dry run and errors -----------------------------------------------------------------------


@pytest.mark.parametrize("kind", ["xlsx", "csv"])
def test_a_dry_run_reports_and_stores_nothing(
    client: TestClient, headers: H, school: dict[str, Any], db_session: Session, kind: str
) -> None:
    data = xlsx(GOOD) if kind == "xlsx" else csv_bytes(GOOD)

    response = send(client, headers[Role.REGISTRAR], data, name=f"s.{kind}")

    assert response.status_code == 200, response.text
    report = response.json()
    assert (report["dry_run"], report["total_rows"], report["valid_rows"], report["created"]) == (
        True,
        3,
        3,
        0,
    )
    assert report["errors"] == []
    assert count(db_session, Student) == 0


def test_errors_name_the_row_and_field_and_a_commit_stores_nothing(
    client: TestClient, headers: H, school: dict[str, Any], db_session: Session
) -> None:
    admit(client, headers[Role.REGISTRAR], admission_no="X-1")
    header = ["admission_no", *HEADER]
    rows = [
        ["", "", "کریم", "male", "", "", "", "", "", "", ""],  # row 2: no first name
        ["", "علی", "کریم", "unknown", "", "", "", "", "", "", ""],  # row 3: gender
        ["", "علی", "کریم", "male", "2014-13-40", "", "", "", "", "", ""],  # row 4: date
        ["", "علی", "کریم", "male", "2099-01-01", "", "", "", "", "", ""],  # row 5: future
        ["X-1", "علی", "کریم", "male", "", "", "", "", "", "", ""],  # row 6: taken number
        ["N-2", "علی", "کریم", "male", "", "", "", "", "", "", ""],  # row 7
        ["N-2", "حسن", "کریم", "male", "", "", "", "", "", "", ""],  # row 8: repeated in file
        [
            "",
            "علی",
            "کریم",
            "male",
            "",
            "",
            "کریم",
            "father",
            "",
            "",
            "",
        ],  # row 9: no guardian phone
        ["", "علی", "کریم", "male", "", "", "", "", "", "Grade 9", "A"],  # row 10: no such class
        ["", "زهرا", "کریم", "female", "", "", "", "", "", "Grade 7", "A"],  # row 11: boys only
        ["", "علی", "کریم", "male", "", "", "", "", "", "Grade 7", ""],  # row 12: no section
    ]
    data = xlsx(rows, header)

    dry = send(client, headers[Role.REGISTRAR], data).json()
    committed = send(client, headers[Role.REGISTRAR], data, dry_run=False)

    found = {(e["row"], e["field"], e["code"]) for e in dry["errors"]}
    assert found == {
        (2, "first_name", "required"),
        (3, "gender", "invalid_choice"),
        (4, "date_of_birth", "invalid_date"),
        (5, "date_of_birth", "in_future"),
        (6, "admission_no", "duplicate"),
        (8, "admission_no", "duplicate"),
        (9, "guardian_phone", "required"),
        (10, "section", "not_found"),
        (11, "section", "gender_mismatch"),
        (12, "section", "required"),
    }
    assert dry["valid_rows"] == 1
    assert committed.status_code == 422
    assert field_codes(committed) == {("file", "import_rejected")}
    assert committed.json()["error"]["details"]["report"]["created"] == 0
    assert count(db_session, Student) == 1  # only the one admitted before


def test_jalali_dates_and_digits_in_any_script(
    client: TestClient, headers: H, school: dict[str, Any], db_session: Session
) -> None:
    header = ["first_name", "father_name", "gender", "date_of_birth", "admission_date", "phone"]
    rows = [
        ["علی", "کریم", "male", "۱۳۹۲/۰۵/۱۴", "١٤٠٥/٠١/٠١", "۰۷۰۰ ۱۲۳ ٤٥٦"],
        ["حسن", "کریم", "male", datetime(2013, 1, 2), "", ""],  # noqa: DTZ001  (Excel date cells have no time zone)
    ]

    jalali = send(
        client, headers[Role.REGISTRAR], xlsx(rows, header), dry_run=False, date_format="jalali"
    )

    assert jalali.status_code == 200, jalali.text
    stored = {s.first_name: s for s in db_session.scalars(select(Student))}
    assert stored["علی"].date_of_birth == date(2013, 8, 5)
    assert stored["علی"].admission_date == date(2026, 3, 21)
    assert stored["علی"].phone == "0700 123 456"
    assert stored["حسن"].date_of_birth == date(2013, 1, 2)

    iso = send(
        client,
        headers[Role.REGISTRAR],
        csv_bytes([["رضا", "کریم", "male", "٢٠١٤-٠٥-٠١", "", ""]], header),
    )
    assert iso.json()["errors"] == []
    wrong = send(
        client,
        headers[Role.REGISTRAR],
        csv_bytes([["رضا", "کریم", "male", "1392/05/14", "", ""]], header),
    )
    assert {
        (e["field"], e["code"]) for e in wrong.json()["errors"]
    } == set()  # 1392-05-14 is a valid Gregorian date…
    impossible = send(
        client,
        headers[Role.REGISTRAR],
        csv_bytes([["رضا", "کریم", "male", "1392/12/31", "", ""]], header),
        date_format="jalali",
    )
    assert {(e["field"], e["code"]) for e in impossible.json()["errors"]} == {
        ("date_of_birth", "invalid_date")
    }


# --- commit -----------------------------------------------------------------------------------


def test_a_clean_file_is_stored_with_guardians_and_enrollments(
    client: TestClient, headers: H, school: dict[str, Any], db_session: Session
) -> None:
    response = send(client, headers[Role.REGISTRAR], xlsx(GOOD), dry_run=False)

    assert response.status_code == 200, response.text
    assert (response.json()["created"], response.json()["enrolled"]) == (3, 2)
    assert count(db_session, Student) == 3
    assert count(db_session, Guardian) == 1  # the same guardian for the two siblings
    ali = db_session.scalars(select(Student).where(Student.first_name == "علی")).one()
    siblings = client.get(f"{STUDENTS}/{ali.id}/siblings", headers=headers[Role.REGISTRAR]).json()
    assert [s["first_name"] for s in siblings["items"]] == ["زهرا"]
    assert count(db_session, Enrollment) == 2
    entry = db_session.scalars(select(AuditLog).where(AuditLog.action == AuditAction.IMPORT)).one()
    assert entry.summary == "Imported 3 students from students.xlsx"


def test_an_existing_guardian_is_linked_not_duplicated(
    client: TestClient, headers: H, school: dict[str, Any], db_session: Session
) -> None:
    admit(
        client,
        headers[Role.REGISTRAR],
        guardians=[
            {"guardian": {"full_name": "کريم احمدی", "phone": "0799 000 111"}, "relation": "father"}
        ],
    )
    rows = [["زهرا", "کریم", "female", "", "", "کریم احمدی", "پدر", "۰۷۹۹ ۰۰۰ ۱۱۱", "", ""]]

    assert send(client, headers[Role.REGISTRAR], xlsx(rows), dry_run=False).status_code == 200

    assert count(db_session, Guardian) == 1


def test_warnings_do_not_stop_an_import(
    client: TestClient, headers: H, school: dict[str, Any], db_session: Session
) -> None:
    admit(
        client,
        headers[Role.REGISTRAR],
        first_name="علی",
        father_name="کريم",
        date_of_birth="2014-05-01",
        admission_no="OLD-1",
    )
    rows = [
        ["علی", "کریم", "male", "2014-05-01", "", "", "", "", "Grade 7", "A"],  # duplicate? fills A
        ["حسن", "کریم", "male", "", "", "", "", "", "Grade 7", "A"],  # A is full: over capacity
    ]

    response = send(client, headers[Role.REGISTRAR], xlsx(rows), dry_run=False)

    assert response.status_code == 200
    warnings = {(w["row"], w["code"]) for w in response.json()["warnings"]}
    assert warnings == {(2, "possible_duplicate"), (3, "over_capacity")}
    assert response.json()["created"] == 2
    forced = db_session.scalars(
        select(AuditLog).where(AuditLog.summary.contains("over capacity"))
    ).all()
    assert len(forced) == 1


@pytest.mark.parametrize(
    ("data", "code"),
    [
        (b"", "required"),
        (b"first_name,gender\nAli,male\n", "missing_columns"),
        ("first_name,father_name,gender\n".encode("utf-16"), "not_utf8"),
        (b"\xd0\xcf\x11\xe0" + b"\x00" * 100, "unsupported_file_type"),
        (b"PK\x03\x04 broken zip", "unreadable"),
        (b"first_name,father_name,gender\n", "empty"),
        (b"x" * (5 * 1024 * 1024 + 1), "file_too_large"),
    ],
)
def test_unusable_files_are_422_on_file(
    client: TestClient, headers: H, data: bytes, code: str
) -> None:
    response = send(client, headers[Role.REGISTRAR], data)

    assert response.status_code == 422
    assert field_codes(response) == {("file", code)}


def test_rows_for_a_closed_year_are_refused(
    client: TestClient, headers: H, school: dict[str, Any], db_session: Session
) -> None:
    # (Rows with a class also need enrollment:manage; every role with students:write has it.)
    client.post(f"{YEARS}", headers=headers[Role.ADMIN], json=Y1404)
    old = client.get(YEARS, headers=headers[Role.ADMIN], params={"sort": "start_date"}).json()[
        "items"
    ][0]
    client.post(f"{YEARS}/{old['id']}/close", headers=headers[Role.ADMIN])

    response = send(client, headers[Role.REGISTRAR], xlsx(GOOD[:1]), academic_year_id=old["id"])

    assert {(e["field"], e["code"]) for e in response.json()["errors"]} == {
        ("section", "year_closed")
    }


def test_500_rows_import_in_under_30_seconds(
    client: TestClient, headers: H, school: dict[str, Any], db_session: Session
) -> None:
    rows = [
        [
            f"شاگرد {i}",
            f"پدر {i % 50}",
            "female" if i % 2 else "male",
            "",
            "",
            f"پدر {i % 50}",
            "father",
            f"0700 {i % 50:03d} 000",
            "7",
            "B",
        ]
        for i in range(500)
    ]
    data = xlsx(rows)

    started = time.perf_counter()
    response = send(client, headers[Role.REGISTRAR], data, dry_run=False)
    elapsed = time.perf_counter() - started

    assert response.status_code == 200, response.text[:500]
    assert (response.json()["created"], response.json()["enrolled"]) == (500, 500)
    assert count(db_session, Guardian) == 50
    assert elapsed < 30, elapsed


# --- export -----------------------------------------------------------------------------------


def test_export_follows_the_filters_in_dari_right_to_left(
    client: TestClient, headers: H, school: dict[str, Any]
) -> None:
    send(client, headers[Role.REGISTRAR], xlsx(GOOD), dry_run=False)

    response = client.get(
        f"{STUDENTS}/export",
        headers=headers[Role.ACCOUNTANT],
        params={"gender": "female", "lang": "fa"},
    )

    assert response.status_code == 200
    assert 'filename="students-' in response.headers["content-disposition"]
    sheet = load_workbook(io.BytesIO(response.content)).worksheets[0]
    assert sheet.sheet_view.rightToLeft is True
    assert sheet.title == "شاگردان"
    rows = list(sheet.iter_rows(values_only=True))
    assert rows[0][:4] == ("شمارهٔ شمولیت", "نام", "تخلص", "نام پدر")
    assert len(rows) == 2
    assert rows[1][1] == "زهرا"
    assert rows[1][5] == "دختر"
    assert rows[1][6] == "1393/11/21"  # 2015-02-10 in the Jalali calendar
    assert rows[1][8] == "Grade 7 B"
    assert rows[1][12:] == ("کریم احمدی", "0799 000 111")


def test_export_in_english_is_left_to_right(
    client: TestClient, headers: H, school: dict[str, Any]
) -> None:
    send(client, headers[Role.REGISTRAR], xlsx(GOOD), dry_run=False)

    response = client.get(
        f"{STUDENTS}/export", headers=headers[Role.REGISTRAR], params={"lang": "en", "sort": "name"}
    )

    sheet = load_workbook(io.BytesIO(response.content)).worksheets[0]
    assert not sheet.sheet_view.rightToLeft
    rows = list(sheet.iter_rows(values_only=True))
    assert rows[0][0] == "Admission no."
    assert [r[1] for r in rows[1:]] == ["Bashir", "زهرا", "علی"]


def test_columns_choose_and_order_what_is_exported(
    client: TestClient, headers: H, school: dict[str, Any]
) -> None:
    send(client, headers[Role.REGISTRAR], xlsx(GOOD), dry_run=False)
    params = {"lang": "en", "sort": "name", "columns": ["class", "first_name", "guardian_phone"]}

    exported = client.get(f"{STUDENTS}/export", headers=headers[Role.REGISTRAR], params=params)
    listed = client.get(f"{STUDENTS}/list-report", headers=headers[Role.REGISTRAR], params=params)

    rows = list(
        load_workbook(io.BytesIO(exported.content)).worksheets[0].iter_rows(values_only=True)
    )
    assert rows[0] == ("Class", "First name", "Guardian's phone")
    report = listed.json()
    assert [c["key"] for c in report["columns"]] == ["class", "first_name", "guardian_phone"]
    assert [c["label"] for c in report["columns"]] == list(rows[0])
    assert [tuple(r) for r in report["rows"]] == [
        tuple("" if v is None else v for v in r) for r in rows[1:]
    ]
    assert (report["language"], report["limited"]) == ("en", False)


@pytest.mark.parametrize("columns", [["nickname"], ["class", "class"]])
def test_unknown_or_repeated_columns_are_refused(
    client: TestClient, headers: H, columns: list[str]
) -> None:
    for path in ("export", "list-report"):
        response = client.get(
            f"{STUDENTS}/{path}", headers=headers[Role.REGISTRAR], params={"columns": columns}
        )
        assert ("columns", "invalid_choice") in {
            (f["field"], f["code"]) for f in response.json()["error"]["details"]["fields"]
        }


def test_the_list_report_needs_students_read(client: TestClient, headers: H) -> None:
    response = client.get(f"{STUDENTS}/list-report", headers=headers[Role.TEACHER])

    assert response.status_code == 403


# --- rule 28 ----------------------------------------------------------------------------------


def test_permissions(client: TestClient, headers: H) -> None:
    teacher, accountant = headers[Role.TEACHER], headers[Role.ACCOUNTANT]

    assert client.get(f"{IMPORT}/template", headers=teacher).status_code == 403
    assert client.get(f"{STUDENTS}/export", headers=teacher).status_code == 403
    assert send(client, teacher, xlsx(GOOD)).status_code == 403
    assert send(client, accountant, xlsx(GOOD)).status_code == 403
    assert client.get(f"{STUDENTS}/export").status_code == 401
    assert client.post(IMPORT, files={"file": ("a.csv", b"x", "text/csv")}).status_code == 401


def test_export_and_import_paths_are_not_student_ids(client: TestClient, headers: H) -> None:
    assert client.get(f"{STUDENTS}/export", headers=headers[Role.ADMIN]).status_code == 200
    assert error_code(client.get(f"{STUDENTS}/9999", headers=headers[Role.ADMIN])) == "not_found"


def test_import_query_validation(client: TestClient, headers: H) -> None:
    response = send(client, headers[Role.REGISTRAR], xlsx(GOOD), date_format="roman")
    assert ("date_format", "enum") in field_codes(response)
    registrar = bearer(login(client, "as-registrar").json()["access_token"])
    assert send(client, registrar, xlsx(GOOD), academic_year_id=0).status_code == 422
