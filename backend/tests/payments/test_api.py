"""Payments, allocation and receipts (P7-03)."""

import datetime as dt
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import clock
from app.core.permissions import Role
from app.modules.invoices.models import Invoice
from app.modules.payments import service
from app.modules.payments.models import Payment
from tests.academics.helpers import Y1405, create_year, field_codes
from tests.auth.helpers import error_code
from tests.students.helpers import admit

H = dict[Role, dict[str, str]]
PAYMENTS = "/api/v1/payments"


class School:
    """1405, Grade 7 A, Tuition 1000 a month. Ali owes months 7, 8 and 9 (due 10 Oct, 10 Nov,
    10 Dec 2026): 3000 in all. Bahar owes nothing."""

    def __init__(self, client: TestClient, headers: H) -> None:
        self.client = client
        admin = self.admin = headers[Role.ADMIN]
        self.accountant = headers[Role.ACCOUNTANT]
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
        tuition = client.post(
            "/api/v1/fee-types",
            headers=admin,
            json={"name": "Tuition", "code": "TUITION", "frequency": "monthly"},
        ).json()
        client.put(
            "/api/v1/fee-plans",
            headers=admin,
            json={
                "academic_year_id": year["id"],
                "cells": [
                    {"grade_level_id": grade["id"], "fee_type_id": tuition["id"], "amount": 1000}
                ],
            },
        )
        self.ali = admit(client, registrar, first_name="Ali", father_name="Karim")
        self.bahar = admit(client, registrar, first_name="Bahar", gender="female")
        self.enrollments = {
            student["id"]: client.post(
                "/api/v1/enrollments",
                headers=registrar,
                json={
                    "student_id": student["id"],
                    "section_id": section["id"],
                    "enrolled_on": "2026-04-01",
                },
            ).json()["id"]
            for student in (self.ali, self.bahar)
        }
        for month, due in ((7, "2026-10-10"), (8, "2026-11-10"), (9, "2026-12-10")):
            client.post(
                "/api/v1/invoices/generate",
                headers=admin,
                json={
                    "period_year": 1405,
                    "period_month": month,
                    "scope": "enrollment",
                    "scope_id": self.enrollments[self.ali["id"]],
                    "due_date": due,
                },
            )
        self.invoices = {
            i["period_month"]: i["id"]
            for i in client.get(
                "/api/v1/invoices", headers=admin, params={"student_id": self.ali["id"]}
            ).json()["items"]
        }

    def pay(self, amount: int, headers: dict[str, str] | None = None, **extra: Any) -> Any:
        body = {
            "student_id": self.ali["id"],
            "amount": amount,
            "paid_on": clock.today().isoformat(),
            "method": "cash",
            **extra,
        }
        return self.client.post(PAYMENTS, headers=headers or self.accountant, json=body)

    def invoice(self, month: int) -> tuple[int, str]:
        i = self.client.get(f"/api/v1/invoices/{self.invoices[month]}", headers=self.admin).json()
        return i["paid_total"], i["status"]

    def void(self, payment_id: int, headers: dict[str, str] | None = None) -> Any:
        return self.client.post(
            f"{PAYMENTS}/{payment_id}/void",
            headers=headers or self.admin,
            json={"reason": "Wrong student"},
        )


@pytest.fixture
def school(client: TestClient, headers: H) -> School:
    return School(client, headers)


# --- taking a payment -------------------------------------------------------------------------


def test_a_payment_goes_to_the_oldest_due_date_first(client: TestClient, school: School) -> None:
    response = school.pay(1500, reference="  ", note="First instalment")

    assert response.status_code == 201, response.text
    receipt = response.json()
    assert receipt["receipt_no"].startswith("RCP-")
    assert [(a["invoice_id"], a["amount"]) for a in receipt["allocations"]] == [
        (school.invoices[7], 1000),
        (school.invoices[8], 500),
    ]
    assert (receipt["student_name"], receipt["father_name"], receipt["section_name"]) == (
        "Ali",
        "Karim",
        "Grade 7 A",
    )
    assert (receipt["balance_after"], receipt["reference"], receipt["note"]) == (
        1500,
        None,
        "First instalment",
    )
    assert receipt["allocations"][0]["description"] == "Tuition"
    assert set(receipt["school"]) >= {"school_name", "receipt_footer", "currency_symbol"}
    assert school.invoice(7) == (1000, "paid")
    assert school.invoice(8) == (500, "partial")
    assert school.invoice(9) == (0, "unpaid")


def test_the_cashier_may_allocate_by_hand(client: TestClient, school: School) -> None:
    response = school.pay(
        700,
        allocations=[
            {"invoice_id": school.invoices[9], "amount": 600},
            {"invoice_id": school.invoices[8], "amount": 100},
        ],
    )

    assert response.status_code == 201, response.text
    assert school.invoice(7) == (0, "unpaid")
    assert school.invoice(8) == (100, "partial")
    assert school.invoice(9) == (600, "partial")


def test_more_than_the_student_owes_is_refused(client: TestClient, school: School) -> None:
    school.pay(1000)

    response = school.pay(2001)
    nothing_owed = school.pay(1, student_id=school.bahar["id"])

    assert (response.status_code, error_code(response)) == (409, "exceeds_outstanding")
    assert response.json()["error"]["details"]["outstanding"] == 2000
    assert error_code(nothing_owed) == "exceeds_outstanding"


def test_a_manual_allocation_must_add_up_and_fit(client: TestClient, school: School) -> None:
    response = school.pay(
        1500,
        allocations=[
            {"invoice_id": school.invoices[7], "amount": 1200},
            {"invoice_id": 9999, "amount": 100},
        ],
    )

    assert field_codes(response) == {
        ("allocations.0.amount", "exceeds_balance"),
        ("allocations.1.invoice_id", "not_open"),
        ("allocations", "sum_mismatch"),
    }


@pytest.mark.parametrize(
    ("extra", "expected"),
    [
        ({"paid_on": "2999-01-01"}, ("paid_on", "in_future")),
        ({"amount": 0}, ("amount", "greater_than_equal")),
        ({"method": "cheque"}, ("method", "enum")),
        ({"student_id": 9999}, ("student_id", "not_found")),
    ],
)
def test_bad_payments_are_refused(
    client: TestClient, school: School, extra: dict[str, Any], expected: tuple[str, str]
) -> None:
    response = school.pay(**{"amount": 100, **extra})

    assert response.status_code == 422
    assert expected in field_codes(response)


def test_tomorrow_is_in_the_future(client: TestClient, school: School) -> None:
    tomorrow = (clock.today() + dt.timedelta(days=1)).isoformat()

    assert ("paid_on", "in_future") in field_codes(school.pay(100, paid_on=tomorrow))


# --- void -------------------------------------------------------------------------------------


def test_a_void_gives_the_invoices_back_what_it_took(
    client: TestClient, school: School, db_session: Session
) -> None:
    school.pay(300)
    payment = school.pay(1500).json()

    response = school.void(payment["id"])
    twice = school.void(payment["id"])

    assert response.status_code == 200, response.text
    voided = response.json()
    assert (voided["status"], voided["void_reason"]) == ("void", "Wrong student")
    assert voided["voided_by"]
    assert school.invoice(7) == (300, "partial")
    assert school.invoice(8) == (0, "unpaid")
    assert (twice.status_code, error_code(twice)) == (409, "invalid_transition")


def test_receipt_numbers_are_sequential_and_never_reused(
    client: TestClient, school: School
) -> None:
    first = school.pay(100).json()
    school.void(first["id"])
    second = school.pay(100).json()
    third = school.pay(100).json()

    numbers = [first["receipt_no"], second["receipt_no"], third["receipt_no"]]
    assert [int(n.rsplit("-", 1)[1]) for n in numbers] == [1, 2, 3]
    listed = client.get(PAYMENTS, headers=school.admin).json()["items"]
    assert sorted(p["receipt_no"] for p in listed) == sorted(numbers)


def test_a_voided_payment_lets_its_invoice_be_voided(client: TestClient, school: School) -> None:
    payment = school.pay(1000).json()
    blocked = client.post(
        f"/api/v1/invoices/{school.invoices[7]}/void", headers=school.admin, json={"reason": "x"}
    )
    school.void(payment["id"])

    freed = client.post(
        f"/api/v1/invoices/{school.invoices[7]}/void", headers=school.admin, json={"reason": "x"}
    )

    assert error_code(blocked) == "invoice_has_payments"
    assert freed.status_code == 200


# --- atomic -----------------------------------------------------------------------------------


def boom(*args: Any, **kwargs: Any) -> None:
    raise RuntimeError("forced failure")


def test_a_payment_that_fails_midway_leaves_no_trace(
    client: TestClient, school: School, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service.audit, "record", boom)

    response = school.pay(1500)

    assert response.status_code == 500
    db_session.expire_all()
    assert db_session.scalar(select(func.count()).select_from(Payment)) == 0
    assert [i.paid_total for i in db_session.scalars(select(Invoice))] == [0, 0, 0]
    monkeypatch.undo()
    assert int(school.pay(100).json()["receipt_no"].rsplit("-", 1)[1]) == 1


def test_a_void_that_fails_midway_leaves_no_trace(
    client: TestClient, school: School, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    payment = school.pay(1500).json()
    monkeypatch.setattr(service.audit, "record", boom)

    response = school.void(payment["id"])

    assert response.status_code == 500
    monkeypatch.undo()
    db_session.expire_all()
    assert school.invoice(7) == (1000, "paid")
    assert school.invoice(8) == (500, "partial")
    assert client.get(f"{PAYMENTS}/{payment['id']}", headers=school.admin).json()["status"] == (
        "valid"
    )


# --- list -------------------------------------------------------------------------------------


def test_filters(client: TestClient, headers: H, school: School, db_session: Session) -> None:
    cash = school.pay(100).json()
    bank = school.pay(200, method="bank", headers=school.admin).json()
    school.void(cash["id"])
    today = clock.today().isoformat()

    def receipts(**params: Any) -> list[str]:
        items = client.get(PAYMENTS, headers=school.admin, params=params).json()["items"]
        return [p["receipt_no"] for p in items]

    assert receipts() == [bank["receipt_no"], cash["receipt_no"]]
    assert receipts(method="bank") == [bank["receipt_no"]]
    assert receipts(status="void") == [cash["receipt_no"]]
    assert receipts(student_id=school.bahar["id"]) == []
    assert receipts(date_from=today, date_to=today) == receipts()
    assert receipts(date_to="2026-01-01") == []
    admin_id = client.get("/api/v1/auth/me", headers=school.admin).json()["id"]
    assert receipts(received_by=admin_id) == [bank["receipt_no"]]


# --- rule 28 ----------------------------------------------------------------------------------


def test_an_accountant_takes_payments_but_cannot_void(
    client: TestClient, headers: H, school: School
) -> None:
    payment = school.pay(100).json()

    response = school.void(payment["id"], headers=school.accountant)

    assert (response.status_code, error_code(response)) == (403, "forbidden")


def test_the_registrar_reads_but_does_not_take_payments(
    client: TestClient, headers: H, school: School
) -> None:
    registrar = headers[Role.REGISTRAR]
    payment = school.pay(100).json()

    assert client.get(PAYMENTS, headers=registrar).status_code == 200
    assert client.get(f"{PAYMENTS}/{payment['id']}", headers=registrar).status_code == 200
    assert school.pay(100, headers=registrar).status_code == 403


def test_teachers_see_no_payments(client: TestClient, headers: H, school: School) -> None:
    assert client.get(PAYMENTS, headers=headers[Role.TEACHER]).status_code == 403
    assert client.get(PAYMENTS).status_code == 401


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [("get", f"{PAYMENTS}/9999", None), ("post", f"{PAYMENTS}/9999/void", {"reason": "x"})],
)
def test_unknown_payments_are_404(
    client: TestClient, school: School, method: str, path: str, body: Any
) -> None:
    response = client.request(method, path, headers=school.admin, json=body)

    assert (response.status_code, error_code(response)) == (404, "not_found")
