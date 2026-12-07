"""The dashboard (P8-01). Built on the attendance tests' school: 1405, Grade 7 A and B, Karim
(user `karim`) teaches MATH in A; Ali, Zahra and Omid in A, Bahar in B. Today is Wednesday
14 Oct 2026 (Mizan 1405)."""

import time
from collections.abc import Callable
from datetime import datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, select
from sqlalchemy.orm import Session

from app.core.permissions import Role
from app.modules.marks.models import MarkSheet, SheetStatus
from app.modules.users.models import User
from tests.attendance.conftest import NOW, TODAY, School
from tests.auth.helpers import bearer, login
from tests.factories import _DEFAULT_HASH, DEFAULT_PASSWORD
from tests.students.helpers import admit

H = dict[Role, dict[str, str]]


class Dashboard(School):
    """Plus: Tuition 1000 for Grade 7, Mizan invoices for everyone, Ali paid 600 today and
    Zahra 1000 earlier; an open midterm; Karim teaches period 1 on Wednesdays in A."""

    def __init__(self, client: TestClient, headers: H, db: Session) -> None:
        super().__init__(client, headers)
        admin = self.admin
        self.accountant = headers[Role.ACCOUNTANT]
        tuition = client.post(
            "/api/v1/fee-types",
            headers=admin,
            json={"name": "Tuition", "code": "TUITION", "frequency": "monthly"},
        ).json()
        client.put(
            "/api/v1/fee-plans",
            headers=admin,
            json={
                "academic_year_id": self.year["id"],
                "cells": [
                    {
                        "grade_level_id": self.grade["id"],
                        "fee_type_id": tuition["id"],
                        "amount": 1000,
                    }
                ],
            },
        )
        client.post(
            "/api/v1/invoices/generate",
            headers=admin,
            json={"period_year": 1405, "period_month": 7, "due_date": "2026-10-10"},
        )
        self.pay(self.zahra, 1000, "2026-10-01")
        self.pay(self.ali, 600, TODAY)
        self.midterm = client.post(
            "/api/v1/exams",
            headers=admin,
            json={"academic_year_id": self.year["id"], "name": "Midterm", "kind": "midterm"},
        ).json()
        client.post(f"/api/v1/exams/{self.midterm['id']}/open", headers=admin)
        period = client.post(
            "/api/v1/periods",
            headers=admin,
            json={"name": "Period 1", "start_time": "08:00", "end_time": "08:40"},
        ).json()
        math_id = client.get(f"/api/v1/sections/{self.a['id']}/assignments", headers=admin).json()[
            "items"
        ][0]["subject_id"]
        response = client.put(
            f"/api/v1/sections/{self.a['id']}/timetable",
            headers=admin,
            json=[{"day_of_week": 4, "period_id": period["id"], "subject_id": math_id}],
        )
        assert response.status_code == 200, response.text
        self.math_id = math_id
        karim = db.scalars(select(User).where(User.username == "karim")).one()
        karim.password_hash, karim.must_change_password = _DEFAULT_HASH, False
        db.flush()
        self.karim_headers = bearer(login(client, "karim", DEFAULT_PASSWORD).json()["access_token"])

    def pay(self, enrollment: dict[str, Any], amount: int, on: str) -> None:
        response = self.client.post(
            "/api/v1/payments",
            headers=self.admin,
            json={
                "student_id": enrollment["student_id"],
                "amount": amount,
                "paid_on": on,
                "method": "cash",
            },
        )
        assert response.status_code == 201, response.text

    def get(self, headers: dict[str, str]) -> dict[str, Any]:
        response = self.client.get("/api/v1/dashboard", headers=headers)
        assert response.status_code == 200, response.text
        result: dict[str, Any] = response.json()
        return result


@pytest.fixture
def school(
    client: TestClient,
    headers: H,
    db_session: Session,
    frozen_clock: Callable[[datetime], None],
) -> Dashboard:
    frozen_clock(NOW)
    return Dashboard(client, headers, db_session)


SCHOOL_WIDE = ("enrollment", "attendance", "finance", "academics")


def test_an_admin_sees_every_school_wide_block(client: TestClient, school: Dashboard) -> None:
    d = school.get(school.admin)

    assert (d["today"], d["academic_year"]["name"]) == (TODAY, "1405")
    assert d["enrollment"]["total"] == 4
    assert d["enrollment"]["by_grade"] == [
        {
            "grade_level_id": school.grade["id"],
            "name": "Grade 7",
            "male": 2,
            "female": 2,
            "total": 4,
        }
    ]
    assert d["enrollment"]["staff_active"] == 1
    attendance = d["attendance"]
    assert (attendance["day_off"], attendance["sections"], attendance["taken"]) == (False, 2, 0)
    assert [s["name"] for s in attendance["not_taken"]] == ["Grade 7 A", "Grade 7 B"]
    finance = d["finance"]
    assert (finance["period_year"], finance["period_month"]) == (1405, 7)
    assert (finance["billed"], finance["collected"], finance["outstanding"]) == (4000, 1600, 2400)
    assert finance["outstanding_all"] == 2400
    assert (finance["today_collected"], finance["today_payments"]) == (600, 1)
    assert [p["student_name"] for p in finance["recent_payments"]] == ["Ali", "Zahra"]
    assert [e["name"] for e in d["academics"]["open_exams"]] == ["Midterm"]
    assert d["teacher"] is None  # the admin has no staff record


def test_attendance_today_counts_present_and_late(client: TestClient, school: Dashboard) -> None:
    client.put(
        school.url(school.a),
        headers=school.admin,
        json=school.day((school.ali, "present"), (school.zahra, "late"), (school.omid, "absent")),
    )

    attendance = school.get(school.admin)["attendance"]

    assert (attendance["taken"], attendance["recorded"], attendance["present"]) == (1, 3, 2)
    assert attendance["present_percent_x100"] == 6667
    assert [s["name"] for s in attendance["not_taken"]] == ["Grade 7 B"]


def test_sheets_awaiting_lock(client: TestClient, school: Dashboard, db_session: Session) -> None:
    client.get(
        f"/api/v1/exams/{school.midterm['id']}/mark-sheets",
        headers=school.admin,
        params={"section_id": school.a["id"]},
    )
    sheet = db_session.scalars(select(MarkSheet)).one()
    sheet.status = SheetStatus.SUBMITTED
    db_session.flush()

    academics = school.get(school.admin)["academics"]

    assert academics["awaiting_lock"] == 1
    assert [(s["section_name"], s["subject_name"]) for s in academics["awaiting"]] == [
        ("Grade 7 A", "Mathematics")
    ]


def test_a_teacher_sees_only_their_own_classes(client: TestClient, school: Dashboard) -> None:
    d = school.get(school.karim_headers)

    assert all(d[block] is None for block in SCHOOL_WIDE)
    teacher = d["teacher"]
    assert teacher["sections"] == [
        {
            "section_id": school.a["id"],
            "name": "Grade 7 A",
            "is_class_teacher": False,
            "subjects": ["MATH"],
        }
    ]
    assert [(t["period_name"], t["section_name"], t["subject_name"]) for t in teacher["today"]] == [
        ("Period 1", "Grade 7 A", "Mathematics")
    ]
    assert [s["name"] for s in teacher["attendance_due"]] == ["Grade 7 A"]
    assert [
        (s["exam_name"], s["section_name"], s["sheet_id"]) for s in teacher["sheets_to_submit"]
    ] == [("Midterm", "Grade 7 A", None)]


def test_taken_attendance_and_submitted_sheets_drop_off_the_teachers_list(
    client: TestClient, school: Dashboard, db_session: Session
) -> None:
    client.put(
        school.url(school.a),
        headers=school.karim_headers,
        json=school.day(
            (school.ali, "present"), (school.zahra, "present"), (school.omid, "present")
        ),
    )
    client.get(
        f"/api/v1/exams/{school.midterm['id']}/mark-sheets",
        headers=school.karim_headers,
        params={"section_id": school.a["id"]},
    )
    draft = school.get(school.karim_headers)["teacher"]
    sheet = db_session.scalars(select(MarkSheet)).one()
    sheet.status = SheetStatus.SUBMITTED
    db_session.flush()

    teacher = school.get(school.karim_headers)["teacher"]

    assert draft["attendance_due"] == []
    assert [s["sheet_id"] for s in draft["sheets_to_submit"]] == [sheet.id]
    assert teacher["sheets_to_submit"] == []


def test_an_accountant_sees_finance_but_no_marks(client: TestClient, school: Dashboard) -> None:
    d = school.get(school.accountant)

    assert d["finance"]["billed"] == 4000
    assert d["enrollment"]["total"] == 4
    assert (d["academics"], d["attendance"], d["teacher"]) == (None, None, None)


def test_a_registrar_sees_enrollment_attendance_and_finance(
    client: TestClient, headers: H, school: Dashboard
) -> None:
    d = school.get(headers[Role.REGISTRAR])

    assert d["enrollment"] is not None and d["attendance"] is not None
    assert d["finance"] is not None
    assert (d["academics"], d["teacher"]) == (None, None)


def test_a_signed_out_visitor_is_refused(client: TestClient, school: Dashboard) -> None:
    assert client.get("/api/v1/dashboard").status_code == 401


def count_queries(
    client: TestClient, db_session: Session, headers: dict[str, str]
) -> tuple[int, float]:
    statements: list[str] = []

    def count(*args: Any) -> None:
        statements.append(args[2])

    db_session.expire_all()
    engine = db_session.get_bind()
    event.listen(engine, "before_cursor_execute", count)
    started = time.perf_counter()
    try:
        response = client.get("/api/v1/dashboard", headers=headers)
    finally:
        event.remove(engine, "before_cursor_execute", count)
    assert response.status_code == 200
    return len(statements), time.perf_counter() - started


def test_a_bigger_school_costs_no_more_queries_and_stays_fast(
    client: TestClient, school: Dashboard, db_session: Session
) -> None:
    small_admin, _ = count_queries(client, db_session, school.admin)
    small_teacher, _ = count_queries(client, db_session, school.karim_headers)
    for n in range(20):
        section = school.section(f"S{n:02d}", school.year)
        for i in range(3):
            student = admit(client, school.registrar, first_name=f"Student {n}-{i}")
            client.post(
                "/api/v1/enrollments",
                headers=school.registrar,
                json={
                    "student_id": student["id"],
                    "section_id": section["id"],
                    "enrolled_on": "2026-09-01",
                },
            )
    client.post(
        "/api/v1/invoices/generate",
        headers=school.admin,
        json={"period_year": 1405, "period_month": 6, "due_date": "2026-09-10"},
    )

    large_admin, elapsed = count_queries(client, db_session, school.admin)
    large_teacher, _ = count_queries(client, db_session, school.karim_headers)

    assert (large_admin, large_teacher) == (small_admin, small_teacher)
    assert elapsed < 0.5
