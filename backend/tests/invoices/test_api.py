"""Invoices and batch generation (P7-02). Month 7 of 1405 (Mizan) is 23 Sep to 22 Oct 2026."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.permissions import Role
from app.core.sequences import SequenceCounter
from app.modules.invoices.models import Invoice
from tests.academics.helpers import Y1405, create_year, field_codes
from tests.auth.helpers import error_code
from tests.students.helpers import admit

H = dict[Role, dict[str, str]]
INVOICES = "/api/v1/invoices"
MIZAN = {"period_year": 1405, "period_month": 7, "due_date": "2026-10-10"}


class School:
    """1405. Grade 7 A: Tuition 1000 and Transport 300 a month, Books 500 a year. Grade 8 has
    no plan. Ali (7A, 10% off tuition), Zahra (7A, withdrawn 1 Sep), Omid (7A, joined 1 Nov),
    Bahar (8A)."""

    def __init__(self, client: TestClient, headers: H) -> None:
        self.client = client
        admin = self.admin = headers[Role.ADMIN]
        registrar = self.registrar = headers[Role.REGISTRAR]
        self.year = create_year(client, admin, Y1405)
        g7, g8 = (
            client.post(
                "/api/v1/grade-levels",
                headers=admin,
                json={"name": f"Grade {n}", "level_number": n},
            ).json()
            for n in (7, 8)
        )
        self.g7 = g7
        self.a7 = self.section(g7)
        self.a8 = self.section(g8)
        self.tuition = self.fee_type("Tuition", "TUITION", "monthly")
        self.transport = self.fee_type("Transport", "TRANSPORT", "monthly")
        self.books = self.fee_type("Books", "BOOKS", "annual")
        client.put(
            "/api/v1/fee-plans",
            headers=admin,
            json={
                "academic_year_id": self.year["id"],
                "cells": [
                    {"grade_level_id": g7["id"], "fee_type_id": self.tuition["id"], "amount": 1000},
                    {
                        "grade_level_id": g7["id"],
                        "fee_type_id": self.transport["id"],
                        "amount": 300,
                    },
                    {"grade_level_id": g7["id"], "fee_type_id": self.books["id"], "amount": 500},
                ],
            },
        )
        self.ali = self.enroll("Ali", self.a7, "2026-04-01")
        self.zahra = self.enroll("Zahra", self.a7, "2026-04-01", gender="female")
        client.post(
            f"/api/v1/enrollments/{self.zahra['id']}/withdraw",
            headers=registrar,
            json={"date": "2026-09-01", "reason": "Moved"},
        )
        self.omid = self.enroll("Omid", self.a7, "2026-11-01")
        self.bahar = self.enroll("Bahar", self.a8, "2026-04-01", gender="female")
        client.post(
            f"/api/v1/enrollments/{self.ali['id']}/discounts",
            headers=admin,
            json={
                "fee_type_id": self.tuition["id"],
                "kind": "percent",
                "value": 10,
                "reason": "Sibling",
            },
        )

    def section(self, grade: dict[str, Any]) -> dict[str, Any]:
        result: dict[str, Any] = self.client.post(
            "/api/v1/sections",
            headers=self.admin,
            json={
                "academic_year_id": self.year["id"],
                "grade_level_id": grade["id"],
                "name": "A",
                "gender": "mixed",
            },
        ).json()
        return result

    def fee_type(self, name: str, code: str, frequency: str) -> dict[str, Any]:
        result: dict[str, Any] = self.client.post(
            "/api/v1/fee-types",
            headers=self.admin,
            json={"name": name, "code": code, "frequency": frequency},
        ).json()
        return result

    def enroll(self, name: str, section: dict[str, Any], on: str, **student: Any) -> dict[str, Any]:
        s = admit(self.client, self.registrar, first_name=name, **student)
        response = self.client.post(
            "/api/v1/enrollments",
            headers=self.registrar,
            json={"student_id": s["id"], "section_id": section["id"], "enrolled_on": on},
        )
        assert response.status_code == 201, response.text
        result: dict[str, Any] = response.json()
        return result

    def generate(self, **extra: Any) -> Any:
        return self.client.post(f"{INVOICES}/generate", headers=self.admin, json={**MIZAN, **extra})

    def invoices(self, **params: Any) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = self.client.get(
            INVOICES, headers=self.admin, params=params
        ).json()["items"]
        return items


@pytest.fixture
def school(client: TestClient, headers: H) -> School:
    return School(client, headers)


def count(db: Session) -> int:
    n: int = db.scalar(select(func.count()).select_from(Invoice))
    return n


# --- generation -------------------------------------------------------------------------------


def test_a_month_invoices_the_students_on_the_roll(client: TestClient, school: School) -> None:
    response = school.generate()

    assert response.status_code == 200, response.text
    result = response.json()
    assert (result["created"], result["skipped"], result["total"], result["dry_run"]) == (
        1,
        0,
        1200,
        False,
    )
    assert [(p["name"], p["code"]) for p in result["problems"]] == [("Bahar", "no_fee_plan")]
    [invoice] = school.invoices()
    assert (invoice["student_name"], invoice["period_month"], invoice["status"]) == (
        "Ali",
        7,
        "unpaid",
    )
    assert invoice["invoice_no"] == "INV-1405-000001"
    detail = client.get(f"{INVOICES}/{invoice['id']}", headers=school.admin).json()
    assert [
        (x["description"], x["amount"], x["discount_amount"], x["net_amount"])
        for x in detail["lines"]
    ] == [
        ("Transport", 300, 0, 300),
        ("Tuition", 1000, 100, 900),
    ]
    assert (detail["subtotal"], detail["discount_total"], detail["total"]) == (1300, 100, 1200)


def test_running_a_month_twice_creates_nothing_more(
    client: TestClient, school: School, db_session: Session
) -> None:
    school.generate()

    again = school.generate().json()

    assert (again["created"], again["skipped"]) == (0, 1)
    assert count(db_session) == 1


def test_a_dry_run_writes_nothing_not_even_a_number(
    client: TestClient, school: School, db_session: Session
) -> None:
    dry = school.generate(dry_run=True).json()

    assert (dry["created"], dry["total"], dry["dry_run"]) == (1, 1200, True)
    assert count(db_session) == 0
    assert (
        db_session.scalar(
            select(func.count())
            .select_from(SequenceCounter)
            .where(SequenceCounter.key.like("invoice%"))
        )
        == 0
    )
    school.generate()
    assert school.invoices()[0]["invoice_no"] == "INV-1405-000001"


@pytest.mark.parametrize(
    ("scope", "attr", "created"),
    [("grade", "g7", 1), ("section", "a8", 0), ("enrollment", "ali", 1)],
)
def test_the_scope_narrows_the_batch(
    client: TestClient, school: School, scope: str, attr: str, created: int
) -> None:
    result = school.generate(scope=scope, scope_id=getattr(school, attr)["id"]).json()

    assert result["created"] == created


def test_a_scope_needs_its_id(client: TestClient, school: School) -> None:
    assert ("scope_id", "required") in field_codes(school.generate(scope="section"))


def test_a_month_outside_every_year_is_refused(client: TestClient, school: School) -> None:
    response = school.generate(period_year=1410)

    assert ("period_month", "outside_year") in field_codes(response)


# --- ahead ------------------------------------------------------------------------------------


def test_invoices_ahead_for_one_student(client: TestClient, school: School) -> None:
    body = {
        "enrollment_id": school.ali["id"],
        "periods": [{"year": 1405, "month": 8}, {"year": 1405, "month": 9}],
        "due_dates": ["2026-11-10", "2026-12-10"],
    }

    first = client.post(f"{INVOICES}/generate-ahead", headers=school.admin, json=body).json()
    again = client.post(f"{INVOICES}/generate-ahead", headers=school.admin, json=body).json()
    mismatch = client.post(
        f"{INVOICES}/generate-ahead",
        headers=school.admin,
        json={**body, "due_dates": ["2026-11-10"]},
    )

    assert (first["created"], first["total"]) == (2, 2400)
    assert (again["created"], again["skipped"]) == (0, 2)
    assert ("due_dates", "count_mismatch") in field_codes(mismatch)
    assert sorted(i["period_month"] for i in school.invoices()) == [8, 9]


# --- manual -----------------------------------------------------------------------------------


def test_a_manual_invoice_takes_amounts_from_the_plan(client: TestClient, school: School) -> None:
    response = client.post(
        INVOICES,
        headers=school.admin,
        json={
            "enrollment_id": school.ali["id"],
            "due_date": "2026-12-20",
            "lines": [
                {"fee_type_id": school.books["id"]},
                {
                    "fee_type_id": school.tuition["id"],
                    "amount": 2000,
                    "description": "Summer class",
                },
            ],
        },
    )

    assert response.status_code == 201, response.text
    invoice = response.json()
    assert [(x["description"], x["amount"], x["discount_amount"]) for x in invoice["lines"]] == [
        ("Books", 500, 0),
        ("Summer class", 2000, 200),
    ]
    assert (invoice["total"], invoice["period_year"]) == (2300, None)


def test_a_manual_line_needs_an_amount_or_a_plan(client: TestClient, school: School) -> None:
    response = client.post(
        INVOICES,
        headers=school.admin,
        json={
            "enrollment_id": school.bahar["id"],
            "due_date": "2026-12-20",
            "lines": [{"fee_type_id": school.books["id"]}, {"fee_type_id": 999}],
        },
    )

    assert field_codes(response) == {
        ("lines.0.amount", "no_fee_plan"),
        ("lines.1.fee_type_id", "not_found"),
    }


# --- void -------------------------------------------------------------------------------------


def test_voiding_frees_the_month(client: TestClient, school: School) -> None:
    school.generate()
    [invoice] = school.invoices()

    voided = client.post(
        f"{INVOICES}/{invoice['id']}/void", headers=school.admin, json={"reason": "Wrong fee"}
    )
    again = school.generate().json()
    twice = client.post(
        f"{INVOICES}/{invoice['id']}/void", headers=school.admin, json={"reason": "x"}
    )

    assert voided.status_code == 200
    assert (voided.json()["status"], voided.json()["void_reason"], voided.json()["balance"]) == (
        "void",
        "Wrong fee",
        0,
    )
    assert again["created"] == 1
    numbers = sorted(i["invoice_no"] for i in school.invoices())
    assert numbers == ["INV-1405-000001", "INV-1405-000002"]  # never reused
    assert error_code(twice) == "invalid_transition"


def test_an_invoice_with_payments_cannot_be_voided(
    client: TestClient, school: School, db_session: Session
) -> None:
    school.generate()
    invoice = db_session.scalars(select(Invoice)).one()
    invoice.paid_total = 500
    db_session.flush()

    response = client.post(
        f"{INVOICES}/{invoice.id}/void", headers=school.admin, json={"reason": "x"}
    )
    no_reason = client.post(f"{INVOICES}/{invoice.id}/void", headers=school.admin, json={})

    assert (response.status_code, error_code(response)) == (409, "invoice_has_payments")
    assert no_reason.status_code == 422


# --- list -------------------------------------------------------------------------------------


def test_filters(client: TestClient, school: School) -> None:
    school.generate()
    client.post(
        INVOICES,
        headers=school.admin,
        json={
            "enrollment_id": school.ali["id"],
            "due_date": "2027-03-01",
            "lines": [{"fee_type_id": school.books["id"]}],
        },
    )

    assert len(school.invoices()) == 2
    assert [i["period_month"] for i in school.invoices(period_year=1405, period_month=7)] == [7]
    assert [i["due_date"] for i in school.invoices(overdue=True)] == ["2026-10-10"]
    assert len(school.invoices(student_id=school.ali["student_id"], status="unpaid")) == 2
    assert school.invoices(section_id=school.a8["id"]) == []


# --- rule 28 ----------------------------------------------------------------------------------


def test_the_registrar_reads_but_does_not_issue(
    client: TestClient, headers: H, school: School
) -> None:
    registrar = headers[Role.REGISTRAR]

    assert client.get(INVOICES, headers=registrar).status_code == 200
    assert client.post(f"{INVOICES}/generate", headers=registrar, json=MIZAN).status_code == 403
    assert (
        client.post(
            INVOICES,
            headers=registrar,
            json={"enrollment_id": 1, "due_date": "2026-12-01", "lines": [{"fee_type_id": 1}]},
        ).status_code
        == 403
    )


def test_teachers_see_no_invoices(client: TestClient, headers: H, school: School) -> None:
    assert client.get(INVOICES, headers=headers[Role.TEACHER]).status_code == 403
    assert client.get(INVOICES).status_code == 401


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [("get", f"{INVOICES}/9999", None), ("post", f"{INVOICES}/9999/void", {"reason": "x"})],
)
def test_unknown_invoices_are_404(
    client: TestClient, school: School, method: str, path: str, body: Any
) -> None:
    response = client.request(method, path, headers=school.admin, json=body)

    assert (response.status_code, error_code(response)) == (404, "not_found")


def test_an_unknown_enrollment_is_a_field_error(client: TestClient, school: School) -> None:
    response = client.post(
        INVOICES,
        headers=school.admin,
        json={
            "enrollment_id": 9999,
            "due_date": "2026-12-01",
            "lines": [{"fee_type_id": school.books["id"]}],
        },
    )

    assert ("enrollment_id", "not_found") in field_codes(response)
