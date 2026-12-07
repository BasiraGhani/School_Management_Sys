"""Collections and income versus expense (P7-10).

Today is 20 Nov 2026. Month 7 of 1405 (Mizan) runs from 23 Sep to 22 Oct 2026, month 8 (Aqrab)
from 23 Oct to 21 Nov. Grade 7 pays Transport 300 and Tuition 1000 a month; generated invoices
list Transport first, then Tuition.

Payments (by hand):
  P1  1 Oct  Ali   1300 cash  (admin)       → Ali's Mizan invoice: Transport 300, Tuition 1000
  P2  1 Oct  Sara   500 bank  (admin)       → Sara's Mizan invoice: Transport 300, Tuition 200
  P3  1 Nov  Sara   900 cash  (accountant)  → Sara's Mizan Tuition 800, then Aqrab Transport 100
  P4  2 Nov  Ali    300 cash  (admin), voided
Expenses: Rent 15000 on 5 Oct, Stationery 900 on 2 Nov, a voided 500 on 3 Nov.
Payroll: Mizan run for one teacher (20000), paid on 20 Oct.
"""

import io
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.core.permissions import Role
from tests.academics.helpers import Y1405, create_year, field_codes
from tests.auth.helpers import error_code
from tests.students.helpers import admit

H = dict[Role, dict[str, str]]
NOW = datetime(2026, 11, 20, 5, 0, tzinfo=UTC)


class Books:
    def __init__(self, client: TestClient, headers: H) -> None:
        self.client = client
        admin = self.admin = headers[Role.ADMIN]
        accountant = self.accountant = headers[Role.ACCOUNTANT]
        registrar = headers[Role.REGISTRAR]
        year = create_year(client, admin, Y1405)
        grade = client.post(
            "/api/v1/grade-levels", headers=admin, json={"name": "Grade 7", "level_number": 7}
        ).json()
        section = client.post(
            "/api/v1/sections",
            headers=admin,
            json={
                "academic_year_id": year["id"],
                "grade_level_id": grade["id"],
                "name": "A",
                "gender": "mixed",
            },
        ).json()
        fee_types = [
            client.post(
                "/api/v1/fee-types",
                headers=admin,
                json={"name": name, "code": name.upper(), "frequency": "monthly"},
            ).json()
            for name in ("Tuition", "Transport")
        ]
        self.tuition, self.transport = fee_types
        client.put(
            "/api/v1/fee-plans",
            headers=admin,
            json={
                "academic_year_id": year["id"],
                "cells": [
                    {"grade_level_id": grade["id"], "fee_type_id": f["id"], "amount": a}
                    for f, a in ((self.tuition, 1000), (self.transport, 300))
                ],
            },
        )
        self.ali = admit(client, registrar, first_name="Ali")
        self.sara = admit(client, registrar, first_name="Sara", gender="female")
        for s in (self.ali, self.sara):
            client.post(
                "/api/v1/enrollments",
                headers=registrar,
                json={
                    "student_id": s["id"],
                    "section_id": section["id"],
                    "enrolled_on": "2026-04-01",
                },
            )
        for month, due in ((7, "2026-10-10"), (8, "2026-11-10")):
            client.post(
                "/api/v1/invoices/generate",
                headers=admin,
                json={"period_year": 1405, "period_month": month, "due_date": due},
            )
        self.pay(self.ali, 1300, "2026-10-01", "cash", admin)
        self.pay(self.sara, 500, "2026-10-01", "bank", admin)
        self.pay(self.sara, 900, "2026-11-01", "cash", accountant)
        voided = self.pay(self.ali, 300, "2026-11-02", "cash", admin)
        client.post(
            f"/api/v1/payments/{voided['id']}/void", headers=admin, json={"reason": "Wrong"}
        )

        rent, paper = (
            client.post("/api/v1/expense-categories", headers=admin, json={"name": n}).json()
            for n in ("Rent", "Stationery")
        )
        self.rent, self.paper = rent, paper
        for category, amount, on in (
            (rent, 15000, "2026-10-05"),
            (paper, 900, "2026-11-02"),
            (paper, 500, "2026-11-03"),
        ):
            e = client.post(
                "/api/v1/expenses",
                headers=admin,
                json={
                    "expense_date": on,
                    "category_id": category["id"],
                    "amount": amount,
                    "description": "x",
                },
            ).json()
        client.post(f"/api/v1/expenses/{e['id']}/void", headers=admin, json={"reason": "Twice"})

        client.post(
            "/api/v1/staff",
            headers=admin,
            json={
                "first_name": "Karim",
                "gender": "male",
                "staff_type": "teacher",
                "base_salary": 20000,
            },
        )
        run = client.post(
            "/api/v1/payroll-runs", headers=admin, json={"period_year": 1405, "period_month": 7}
        ).json()
        client.post(f"/api/v1/payroll-runs/{run['id']}/finalize", headers=admin)
        client.post(
            f"/api/v1/payroll-runs/{run['id']}/pay",
            headers=admin,
            json={"paid_on": "2026-10-20", "payment_method": "bank"},
        )

    def pay(
        self, student: dict[str, Any], amount: int, on: str, method: str, who: dict[str, str]
    ) -> Any:
        response = self.client.post(
            "/api/v1/payments",
            headers=who,
            json={"student_id": student["id"], "amount": amount, "paid_on": on, "method": method},
        )
        assert response.status_code == 201, response.text
        return response.json()

    def get(self, path: str, **params: Any) -> Any:
        response = self.client.get(f"/api/v1{path}", headers=self.accountant, params=params)
        assert response.status_code == 200, response.text
        return response.json()


@pytest.fixture
def books(client: TestClient, headers: H, frozen_clock: Callable[[datetime], None]) -> Books:
    frozen_clock(NOW)
    return Books(client, headers)


def rows(report: dict[str, Any]) -> list[tuple[str, int, int]]:
    return [(r["label"], r["payments"], r["amount"]) for r in report["rows"]]


RANGE = {"date_from": "2026-10-01", "date_to": "2026-11-20"}


# --- collections ------------------------------------------------------------------------------


def test_collections_by_day_leave_out_the_void_payment(client: TestClient, books: Books) -> None:
    report = books.get("/finance/collections", **RANGE)

    assert rows(report) == [("2026-10-01", 2, 1800), ("2026-11-01", 1, 900)]
    assert (report["payments"], report["total"]) == (3, 2700)


def test_collections_by_method_and_cashier(client: TestClient, books: Books, headers: H) -> None:
    by_method = books.get("/finance/collections", group_by="method", **RANGE)
    by_cashier = books.get("/finance/collections", group_by="cashier", **RANGE)

    assert rows(by_method) == [("cash", 2, 2200), ("bank", 1, 500)]
    assert [(r["payments"], r["amount"]) for r in by_cashier["rows"]] == [(2, 1800), (1, 900)]
    assert all(r["label"] for r in by_cashier["rows"])
    assert by_method["total"] == by_cashier["total"] == 2700


def test_collections_by_fee_type_follow_the_invoice_lines(client: TestClient, books: Books) -> None:
    report = books.get("/finance/collections", group_by="fee_type", **RANGE)
    november = books.get(
        "/finance/collections", group_by="fee_type", date_from="2026-11-01", date_to="2026-11-30"
    )

    assert rows(report) == [("Tuition", 3, 2000), ("Transport", 3, 700)]
    assert sum(r["amount"] for r in report["rows"]) == report["total"]
    # P3 alone: Sara's Mizan Transport was already paid by P2, so P3 starts on Tuition.
    assert rows(november) == [("Tuition", 1, 800), ("Transport", 1, 100)]
    assert november["total"] == 900


def test_a_range_that_ends_before_it_starts_is_refused(client: TestClient, books: Books) -> None:
    response = client.get(
        "/api/v1/finance/collections",
        headers=books.accountant,
        params={"date_from": "2026-11-02", "date_to": "2026-11-01"},
    )

    assert ("date_to", "end_before_start") in field_codes(response)


# --- income and expense -----------------------------------------------------------------------


def test_income_and_expense_by_month(client: TestClient, books: Books) -> None:
    report = books.get("/finance/income-expense", year=1405)

    assert [c["name"] for c in report["categories"]] == ["Rent", "Stationery"]
    months = {m["month"]: m for m in report["months"]}
    assert len(months) == 12
    mizan, aqrab = months[7], months[8]
    assert (mizan["first_day"], mizan["last_day"]) == ("2026-09-23", "2026-10-22")
    assert (mizan["income"], [e["amount"] for e in mizan["expenses"]], mizan["payroll"]) == (
        1800,
        [15000, 0],
        20000,
    )
    assert (mizan["expense_total"], mizan["net"]) == (35000, -33200)
    assert (aqrab["income"], [e["amount"] for e in aqrab["expenses"]], aqrab["payroll"]) == (
        900,
        [0, 900],
        0,
    )
    assert (aqrab["expense_total"], aqrab["net"]) == (900, 0)
    assert months[1]["net"] == 0
    totals = report["totals"]
    assert (totals["income"], [e["amount"] for e in totals["expenses"]], totals["payroll"]) == (
        2700,
        [15000, 900],
        20000,
    )
    assert (totals["expense_total"], totals["net"]) == (35900, -33200)
    assert sum(m["net"] for m in report["months"]) == totals["net"]


def test_a_year_without_records_is_all_zero(client: TestClient, books: Books) -> None:
    report = books.get("/finance/income-expense", year=1406)

    assert report["categories"] == []
    assert report["totals"]["net"] == 0


# --- xlsx -------------------------------------------------------------------------------------


def sheet(response: Any) -> tuple[Any, list[tuple[Any, ...]]]:
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    ws = load_workbook(io.BytesIO(response.content)).active
    return ws, [tuple(r) for r in ws.iter_rows(values_only=True)]


def test_collections_export_as_xlsx(client: TestClient, books: Books) -> None:
    _sheet, data = sheet(
        client.get(
            "/api/v1/finance/collections",
            headers=books.accountant,
            params={**RANGE, "group_by": "method", "format": "xlsx", "lang": "en"},
        )
    )

    assert data == [
        ("Method", "Payments", "Amount"),
        ("Cash", 2, 2200),
        ("Bank", 1, 500),
        ("Total", 3, 2700),
    ]


def test_income_and_expense_export_as_xlsx_in_pashto(client: TestClient, books: Books) -> None:
    ws, data = sheet(
        client.get(
            "/api/v1/finance/income-expense",
            headers=books.accountant,
            params={"year": 1405, "format": "xlsx", "lang": "ps"},
        )
    )

    assert ws.sheet_view.rightToLeft is True
    assert data[0][2:4] == ("Rent", "Stationery")
    assert data[7] == ("1405/07", 1800, 15000, 0, 20000, 35000, -33200)
    assert data[-1][1:] == (2700, 15000, 900, 20000, 35900, -33200)


# --- rule 28 ----------------------------------------------------------------------------------


@pytest.mark.parametrize("role", [Role.REGISTRAR, Role.TEACHER])
def test_only_finance_report_readers(
    client: TestClient, headers: H, books: Books, role: Role
) -> None:
    for path, params in (
        ("/finance/collections", RANGE),
        ("/finance/income-expense", {"year": 1405}),
    ):
        response = client.get(f"/api/v1{path}", headers=headers[role], params=params)
        assert (response.status_code, error_code(response)) == (403, "forbidden")


@pytest.mark.parametrize(
    ("path", "params"),
    [
        ("/finance/collections", {"date_from": "2026-10-01"}),
        ("/finance/collections", {**RANGE, "group_by": "student"}),
        ("/finance/collections", {**RANGE, "format": "pdf"}),
        ("/finance/income-expense", {}),
        ("/finance/income-expense", {"year": 0}),
    ],
)
def test_bad_parameters_are_422(
    client: TestClient, books: Books, path: str, params: dict[str, Any]
) -> None:
    response = client.get(f"/api/v1{path}", headers=books.accountant, params=params)

    assert response.status_code == 422
