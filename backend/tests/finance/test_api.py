"""Student ledger, outstanding balances, defaulters, family view (P7-04).

Today is 20 Nov 2026. Tuition is 1000 a month; months 7, 8 and 9 of 1405 are due on 10 Oct,
10 Nov and 10 Dec, so the first two are overdue."""

import io
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import event, select
from sqlalchemy.orm import Session

from app.core.permissions import Role
from app.modules.invoices.models import Invoice, InvoiceStatus
from tests.academics.helpers import Y1405, create_year
from tests.auth.helpers import error_code
from tests.students.helpers import admit, guardian_body

H = dict[Role, dict[str, str]]
NOW = datetime(2026, 11, 20, 5, 0, tzinfo=UTC)
TODAY = "2026-11-20"
MONTHS = ((7, "2026-10-10"), (8, "2026-11-10"), (9, "2026-12-10"))


class School:
    """Grade 7 (A, B) and Grade 8 (A). Ali and Sara in 7A share their father Karim (primary);
    Omid in 7B; Bahar in 8A, with no guardian. Each owes months 7, 8 and 9."""

    def __init__(self, client: TestClient, headers: H) -> None:
        self.client = client
        admin = self.admin = headers[Role.ADMIN]
        registrar = headers[Role.REGISTRAR]
        self.year = create_year(client, admin, Y1405)
        self.grades = {
            n: client.post(
                "/api/v1/grade-levels",
                headers=admin,
                json={"name": f"Grade {n}", "level_number": n},
            ).json()
            for n in (7, 8)
        }
        self.sections = {
            key: self.section(self.grades[n], name)
            for key, n, name in (("7A", 7, "A"), ("7B", 7, "B"), ("8A", 8, "A"))
        }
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
                    {"grade_level_id": g["id"], "fee_type_id": tuition["id"], "amount": 1000}
                    for g in self.grades.values()
                ],
            },
        )
        karim = {
            "guardian": guardian_body(full_name="Karim", phone="0700 555 111"),
            "relation": "father",
            "is_primary": True,
        }
        self.ali = admit(client, registrar, first_name="Ali", guardians=[karim])
        self.karim_id = client.get(
            f"/api/v1/students/{self.ali['id']}/guardians", headers=admin
        ).json()["items"][0]["guardian_id"]
        self.sara = admit(
            client,
            registrar,
            first_name="Sara",
            gender="female",
            guardians=[{"guardian_id": self.karim_id, "relation": "father", "is_primary": True}],
        )
        self.omid = admit(client, registrar, first_name="Omid")
        self.bahar = admit(client, registrar, first_name="Bahar", gender="female")
        for student, key in (
            (self.ali, "7A"),
            (self.sara, "7A"),
            (self.omid, "7B"),
            (self.bahar, "8A"),
        ):
            response = client.post(
                "/api/v1/enrollments",
                headers=registrar,
                json={
                    "student_id": student["id"],
                    "section_id": self.sections[key]["id"],
                    "enrolled_on": "2026-04-01",
                },
            )
            assert response.status_code == 201, response.text
        for month, due in MONTHS:
            client.post(
                "/api/v1/invoices/generate",
                headers=admin,
                json={"period_year": 1405, "period_month": month, "due_date": due},
            )

    def section(self, grade: dict[str, Any], name: str) -> dict[str, Any]:
        result: dict[str, Any] = self.client.post(
            "/api/v1/sections",
            headers=self.admin,
            json={
                "academic_year_id": self.year["id"],
                "grade_level_id": grade["id"],
                "name": name,
                "gender": "mixed",
            },
        ).json()
        return result

    def pay(self, student: dict[str, Any], amount: int, **extra: Any) -> dict[str, Any]:
        response = self.client.post(
            "/api/v1/payments",
            headers=self.admin,
            json={
                "student_id": student["id"],
                "amount": amount,
                "paid_on": TODAY,
                "method": "cash",
                **extra,
            },
        )
        assert response.status_code == 201, response.text
        result: dict[str, Any] = response.json()
        return result

    def invoice_id(self, student: dict[str, Any], month: int) -> int:
        items = self.client.get(
            "/api/v1/invoices",
            headers=self.admin,
            params={"student_id": student["id"], "period_month": month, "status": "unpaid"},
        ).json()["items"]
        result: int = items[0]["id"]
        return result

    def get(self, path: str, **params: Any) -> Any:
        response = self.client.get(f"/api/v1{path}", headers=self.admin, params=params)
        assert response.status_code == 200, response.text
        return response.json()

    def ledger(self, student: dict[str, Any]) -> Any:
        return self.get(f"/students/{student['id']}/ledger")


@pytest.fixture
def school(client: TestClient, headers: H, frozen_clock: Callable[[datetime], None]) -> School:
    frozen_clock(NOW)
    return School(client, headers)


def open_balance(db: Session, student_id: int) -> int:
    db.expire_all()
    return sum(
        i.total - i.paid_total
        for i in db.scalars(
            select(Invoice).where(
                Invoice.student_id == student_id,
                Invoice.status.in_([InvoiceStatus.UNPAID, InvoiceStatus.PARTIAL]),
            )
        )
    )


# --- ledger -----------------------------------------------------------------------------------


def test_the_ledger_runs_invoices_and_payments_in_order(client: TestClient, school: School) -> None:
    school.pay(school.ali, 1500)

    ledger = school.ledger(school.ali)

    assert ledger["student_name"] == "Ali"
    assert [(e["kind"], e["debit"], e["credit"], e["balance"]) for e in ledger["entries"]] == [
        ("invoice", 1000, 0, 1000),
        ("invoice", 1000, 0, 2000),
        ("invoice", 1000, 0, 3000),
        ("payment", 0, 1500, 1500),
    ]
    assert ledger["totals"] == {"billed": 3000, "paid": 1500, "balance": 1500}
    assert ledger["entries"][0]["number"].startswith("INV-")
    assert ledger["entries"][3]["method"] == "cash"


def test_void_items_are_shown_flagged_and_left_out(
    client: TestClient, school: School, db_session: Session
) -> None:
    payment = school.pay(school.ali, 1200)
    client.post(
        f"/api/v1/payments/{payment['id']}/void", headers=school.admin, json={"reason": "Wrong"}
    )
    client.post(
        f"/api/v1/invoices/{school.invoice_id(school.ali, 9)}/void",
        headers=school.admin,
        json={"reason": "Holiday"},
    )
    school.pay(school.ali, 300)

    ledger = school.ledger(school.ali)

    assert [(e["kind"], e["void"], e["balance"]) for e in ledger["entries"]] == [
        ("invoice", False, 1000),
        ("invoice", False, 2000),
        ("invoice", True, 2000),
        ("payment", True, 2000),
        ("payment", False, 1700),
    ]
    assert ledger["totals"] == {"billed": 2000, "paid": 300, "balance": 1700}
    assert ledger["totals"]["balance"] == open_balance(db_session, school.ali["id"])


@pytest.mark.parametrize(
    "steps",
    [
        [],
        [("pay", 3000)],
        [("pay", 700), ("pay", 900)],
        [("pay", 2500), ("void_last", 0)],
        [("void_invoice", 7), ("pay", 400)],
        [("pay", 1000), ("void_last", 0), ("void_invoice", 7), ("pay", 2000)],
    ],
)
def test_the_ledger_balance_is_the_sum_of_open_invoices(
    client: TestClient, school: School, db_session: Session, steps: list[tuple[str, int]]
) -> None:
    last: dict[str, Any] = {}
    for step, value in steps:
        if step == "pay":
            last = school.pay(school.ali, value)
        elif step == "void_last":
            client.post(
                f"/api/v1/payments/{last['id']}/void", headers=school.admin, json={"reason": "x"}
            )
        else:
            client.post(
                f"/api/v1/invoices/{school.invoice_id(school.ali, value)}/void",
                headers=school.admin,
                json={"reason": "x"},
            )

    ledger = school.ledger(school.ali)

    assert ledger["totals"]["balance"] == open_balance(db_session, school.ali["id"])
    assert ledger["entries"][-1]["balance"] == ledger["totals"]["balance"]


# --- outstanding ------------------------------------------------------------------------------


def test_outstanding_by_section_and_by_grade(client: TestClient, school: School) -> None:
    school.pay(school.ali, 1500)
    school.pay(school.bahar, 3000)

    by_section = school.get("/finance/outstanding")
    by_grade = school.get(
        "/finance/outstanding", group_by="grade", academic_year_id=school.year["id"]
    )

    assert [(r["name"], r["billed"], r["paid"], r["outstanding"]) for r in by_section["rows"]] == [
        ("Grade 7 A", 6000, 1500, 4500),
        ("Grade 7 B", 3000, 0, 3000),
        ("Grade 8 A", 3000, 3000, 0),
    ]
    assert [(r["name"], r["outstanding"]) for r in by_grade["rows"]] == [
        ("Grade 7", 7500),
        ("Grade 8", 0),
    ]
    assert (
        by_section["totals"]
        == by_grade["totals"]
        == {"billed": 12000, "paid": 4500, "balance": 7500}
    )


def test_outstanding_for_another_year_is_empty(client: TestClient, school: School) -> None:
    other = school.get("/finance/outstanding", academic_year_id=9999)

    assert (other["rows"], other["totals"]["billed"]) == ([], 0)


def queries(school: School, db_session: Session, path: str) -> int:
    statements: list[str] = []

    def count(*args: Any) -> None:
        statements.append(args[2])

    db_session.expire_all()
    engine = db_session.get_bind()
    event.listen(engine, "before_cursor_execute", count)
    try:
        school.get(path)
    finally:
        event.remove(engine, "before_cursor_execute", count)
    return len(statements)


@pytest.mark.parametrize("path", ["/finance/outstanding", "/finance/defaulters"])
def test_a_report_for_50_sections_takes_a_fixed_number_of_queries(
    client: TestClient, headers: H, school: School, db_session: Session, path: str
) -> None:
    small = queries(school, db_session, path)
    registrar = headers[Role.REGISTRAR]
    for n in range(50):
        section = school.section(school.grades[8], f"S{n:02d}")
        student = admit(
            client,
            registrar,
            first_name=f"Student {n}",
            guardians=[{"guardian_id": school.karim_id, "relation": "uncle"}],
        )
        client.post(
            "/api/v1/enrollments",
            headers=registrar,
            json={
                "student_id": student["id"],
                "section_id": section["id"],
                "enrolled_on": "2026-04-01",
            },
        )
    client.post(
        "/api/v1/invoices/generate",
        headers=school.admin,
        json={"period_year": 1405, "period_month": 6, "due_date": "2026-09-10"},
    )

    large = school.get(path)["rows"]

    assert len(large) >= 50
    assert queries(school, db_session, path) == small


# --- defaulters -------------------------------------------------------------------------------


def test_defaulters_are_students_with_overdue_balances(client: TestClient, school: School) -> None:
    school.pay(school.ali, 1500)  # month 7 paid, month 8 half paid
    school.pay(school.bahar, 2000)  # months 7 and 8 paid; month 9 is not due yet
    client.post(
        f"/api/v1/invoices/{school.invoice_id(school.omid, 7)}/void",
        headers=school.admin,
        json={"reason": "Scholarship"},
    )

    report = school.get("/finance/defaulters")

    rows = [
        (
            r["student_name"],
            r["overdue_balance"],
            r["invoices"],
            r["oldest_due_date"],
            r["days_overdue"],
        )
        for r in report["rows"]
    ]
    assert rows == [
        ("Sara", 2000, 2, "2026-10-10", 41),
        ("Ali", 500, 1, "2026-11-10", 10),
        ("Omid", 1000, 1, "2026-11-10", 10),
    ]
    assert (report["as_of"], report["total"]) == (TODAY, 3500)
    sara = report["rows"][0]
    assert (sara["section_name"], sara["guardian_name"], sara["guardian_phone"]) == (
        "Grade 7 A",
        "Karim",
        "0700 555 111",
    )
    assert report["rows"][2]["guardian_phone"] is None


def test_defaulters_filter_by_days_section_and_grade(client: TestClient, school: School) -> None:
    def names(**params: Any) -> list[str]:
        return [r["student_name"] for r in school.get("/finance/defaulters", **params)["rows"]]

    assert names(days_overdue=10) == ["Ali", "Bahar", "Omid", "Sara"]
    assert names(days_overdue=41) == []
    assert names(section_id=school.sections["7B"]["id"]) == ["Omid"]
    assert names(grade_level_id=school.grades[8]["id"]) == ["Bahar"]
    assert school.get("/finance/defaulters", days_overdue=10)["rows"][0]["invoices"] == 1


# --- exports (P7-08) --------------------------------------------------------------------------


def sheet_rows(response: Any) -> tuple[Any, list[tuple[Any, ...]]]:
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert "attachment" in response.headers["content-disposition"]
    sheet = load_workbook(io.BytesIO(response.content)).active
    return sheet, [tuple(row) for row in sheet.iter_rows(values_only=True)]


def test_the_outstanding_report_exports_with_a_total_row(
    client: TestClient, school: School
) -> None:
    school.pay(school.ali, 1500)

    sheet, rows = sheet_rows(
        client.get(
            "/api/v1/finance/outstanding/export",
            headers=school.admin,
            params={"group_by": "grade", "lang": "en"},
        )
    )

    assert rows == [
        ("Grade", "Billed", "Paid", "Outstanding"),
        ("Grade 7", 9000, 1500, 7500),
        ("Grade 8", 3000, 0, 3000),
        ("Total", 12000, 1500, 10500),
    ]
    assert sheet.sheet_view.rightToLeft is not True


def test_the_defaulters_report_exports_right_to_left_in_dari(
    client: TestClient, school: School
) -> None:
    sheet, rows = sheet_rows(
        client.get(
            "/api/v1/finance/defaulters/export",
            headers=school.admin,
            params={"section_id": school.sections["7B"]["id"], "lang": "fa"},
        )
    )

    assert sheet.sheet_view.rightToLeft is True
    assert rows[0][:2] == ("نمبر شمولیت", "شاگرد")
    assert rows[1][1:7] == ("Omid", "Grade 7 B", 2000, 2, "1405/07/18", 41)


def test_teachers_cannot_export_finance(client: TestClient, headers: H, school: School) -> None:
    for path in ("/finance/outstanding/export", "/finance/defaulters/export"):
        response = client.get(f"/api/v1{path}", headers=headers[Role.TEACHER])
        assert (response.status_code, error_code(response)) == (403, "forbidden")


def test_a_bad_export_parameter_is_422(client: TestClient, school: School) -> None:
    response = client.get(
        "/api/v1/finance/defaulters/export", headers=school.admin, params={"lang": "xx"}
    )

    assert response.status_code == 422


# --- family -----------------------------------------------------------------------------------


def test_a_familys_balances(client: TestClient, school: School) -> None:
    school.pay(school.sara, 1200)

    family = school.get(f"/guardians/{school.karim_id}/ledger-summary")

    assert (family["guardian_name"], family["phone"]) == ("Karim", "0700 555 111")
    assert [
        (s["student_name"], s["section_name"], s["billed"], s["paid"], s["balance"], s["overdue"])
        for s in family["students"]
    ] == [
        ("Ali", "Grade 7 A", 3000, 0, 3000, 2000),
        ("Sara", "Grade 7 A", 3000, 1200, 1800, 800),
    ]
    assert family["totals"] == {"billed": 6000, "paid": 1200, "balance": 4800}


# --- rule 28 ----------------------------------------------------------------------------------


@pytest.mark.parametrize("role", [Role.REGISTRAR, Role.ACCOUNTANT])
def test_finance_staff_read_the_reports(
    client: TestClient, headers: H, school: School, role: Role
) -> None:
    for path in (
        f"/students/{school.ali['id']}/ledger",
        "/finance/outstanding",
        "/finance/defaulters",
        f"/guardians/{school.karim_id}/ledger-summary",
    ):
        assert client.get(f"/api/v1{path}", headers=headers[role]).status_code == 200


def test_teachers_see_no_finance(client: TestClient, headers: H, school: School) -> None:
    teacher = headers[Role.TEACHER]

    for path in (
        f"/students/{school.ali['id']}/ledger",
        "/finance/outstanding",
        "/finance/defaulters",
        f"/guardians/{school.karim_id}/ledger-summary",
    ):
        response = client.get(f"/api/v1{path}", headers=teacher)
        assert (response.status_code, error_code(response)) == (403, "forbidden")


@pytest.mark.parametrize("path", ["/students/9999/ledger", "/guardians/9999/ledger-summary"])
def test_unknown_students_and_guardians_are_404(
    client: TestClient, school: School, path: str
) -> None:
    response = client.get(f"/api/v1{path}", headers=school.admin)

    assert (response.status_code, error_code(response)) == (404, "not_found")


@pytest.mark.parametrize(
    ("path", "params"),
    [
        ("/finance/outstanding", {"group_by": "student"}),
        ("/finance/defaulters", {"days_overdue": -1}),
    ],
)
def test_bad_report_parameters_are_422(
    client: TestClient, school: School, path: str, params: dict[str, Any]
) -> None:
    response = client.get(f"/api/v1{path}", headers=school.admin, params=params)

    assert response.status_code == 422
