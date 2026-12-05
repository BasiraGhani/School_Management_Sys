"""Fee types, fee plans and discounts (P7-01)."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import AuditLog
from app.core.permissions import Role
from app.modules.fees.service import seed_fee_types
from app.modules.users.models import User
from tests.academics.helpers import Y1404, Y1405, Y1406, YEARS, create_year, field_codes
from tests.auth.helpers import error_code
from tests.students.helpers import admit

H = dict[Role, dict[str, str]]
TYPES = "/api/v1/fee-types"
PLANS = "/api/v1/fee-plans"


class Fees:
    """1405 and 1406; Grades 7 and 8; Tuition (monthly) and Books (annual); Ali in 7A."""

    def __init__(self, client: TestClient, headers: H) -> None:
        self.client = client
        admin = self.admin = headers[Role.ADMIN]
        self.year = create_year(client, admin, Y1405)
        self.next = create_year(client, admin, Y1406)
        self.g7, self.g8 = (
            client.post(
                "/api/v1/grade-levels",
                headers=admin,
                json={"name": f"Grade {n}", "level_number": n},
            ).json()
            for n in (7, 8)
        )
        self.tuition = self.fee_type("Tuition", "tuition", "monthly")
        self.books = self.fee_type("Books", "BOOKS", "annual")
        section = client.post(
            "/api/v1/sections",
            headers=admin,
            json={
                "academic_year_id": self.year["id"],
                "grade_level_id": self.g7["id"],
                "name": "A",
                "gender": "mixed",
            },
        ).json()
        student = admit(client, headers[Role.REGISTRAR], first_name="Ali")
        self.ali = client.post(
            "/api/v1/enrollments",
            headers=headers[Role.REGISTRAR],
            json={"student_id": student["id"], "section_id": section["id"]},
        ).json()

    def fee_type(self, name: str, code: str, frequency: str) -> dict[str, Any]:
        response = self.client.post(
            TYPES, headers=self.admin, json={"name": name, "code": code, "frequency": frequency}
        )
        assert response.status_code == 201, response.text
        result: dict[str, Any] = response.json()
        return result

    def save(self, year: dict[str, Any], *cells: tuple[dict[str, Any], dict[str, Any], Any]) -> Any:
        body = {
            "academic_year_id": year["id"],
            "cells": [
                {"grade_level_id": g["id"], "fee_type_id": f["id"], "amount": amount}
                for g, f, amount in cells
            ],
        }
        return self.client.put(PLANS, headers=self.admin, json=body)

    def discounts(self) -> str:
        return f"/api/v1/enrollments/{self.ali['id']}/discounts"


@pytest.fixture
def fees(client: TestClient, headers: H) -> Fees:
    return Fees(client, headers)


# --- fee types --------------------------------------------------------------------------------


def test_fee_types_have_unique_upper_case_codes(client: TestClient, fees: Fees) -> None:
    assert fees.tuition["code"] == "TUITION"
    again = client.post(
        TYPES, headers=fees.admin, json={"name": "Fees", "code": "Tuition", "frequency": "term"}
    )

    assert (again.status_code, error_code(again)) == (409, "duplicate")
    assert again.json()["error"]["details"]["field"] == "code"
    listed = client.get(TYPES, headers=fees.admin).json()["items"]
    assert [f["name"] for f in listed] == ["Books", "Tuition"]


def test_a_fee_type_in_use_is_deactivated_not_deleted(client: TestClient, fees: Fees) -> None:
    fees.save(fees.year, (fees.g7, fees.tuition, 500))
    url = f"{TYPES}/{fees.tuition['id']}"

    deleted = client.delete(url, headers=fees.admin)
    deactivated = client.patch(url, headers=fees.admin, json={"is_active": False})

    assert (deleted.status_code, error_code(deleted)) == (409, "has_dependents")
    assert deactivated.json()["is_active"] is False
    active = client.get(TYPES, headers=fees.admin, params={"active": True}).json()["items"]
    assert [f["code"] for f in active] == ["BOOKS"]
    assert client.delete(f"{TYPES}/{fees.books['id']}", headers=fees.admin).status_code == 204


def test_seed_adds_the_five_usual_fee_types_once(db_session: Session) -> None:
    assert seed_fee_types(db_session) == 5
    assert seed_fee_types(db_session) == 0


# --- fee plans --------------------------------------------------------------------------------


def test_a_fee_plan_is_a_grade_by_fee_type_matrix(client: TestClient, fees: Fees) -> None:
    saved = fees.save(
        fees.year,
        (fees.g7, fees.tuition, 500),
        (fees.g8, fees.tuition, 600),
        (fees.g7, fees.books, 0),
    )

    assert saved.status_code == 200, saved.text
    plan = client.get(
        PLANS, headers=fees.admin, params={"academic_year_id": fees.year["id"]}
    ).json()
    assert [g["name"] for g in plan["grades"]] == ["Grade 7", "Grade 8"]
    assert [f["code"] for f in plan["fee_types"]] == ["BOOKS", "TUITION"]
    cells = {(c["grade_level_id"], c["fee_type_id"]): c["amount"] for c in plan["cells"]}
    assert cells == {
        (fees.g7["id"], fees.tuition["id"]): 500,
        (fees.g8["id"], fees.tuition["id"]): 600,
        (fees.g7["id"], fees.books["id"]): 0,
    }


def test_saving_updates_and_removes_cells(
    client: TestClient, fees: Fees, db_session: Session
) -> None:
    fees.save(fees.year, (fees.g7, fees.tuition, 500), (fees.g8, fees.tuition, 600))

    plan = fees.save(fees.year, (fees.g7, fees.tuition, 550), (fees.g8, fees.tuition, None)).json()

    assert [(c["grade_level_id"], c["amount"]) for c in plan["cells"]] == [(fees.g7["id"], 550)]
    entry = db_session.scalars(
        select(AuditLog).where(AuditLog.entity_type == "fee_plan").order_by(AuditLog.id.desc())
    ).first()
    assert entry is not None
    assert entry.summary == "Changed 2 fee plan amount(s) of 1405"


@pytest.mark.parametrize("amount", [-1, 10.5, 1_000_000_001])
def test_amounts_are_non_negative_whole_numbers(
    client: TestClient, fees: Fees, amount: Any
) -> None:
    response = fees.save(fees.year, (fees.g7, fees.tuition, amount))

    assert response.status_code == 422


def test_unknown_grades_or_fee_types_are_refused(client: TestClient, fees: Fees) -> None:
    response = client.put(
        PLANS,
        headers=fees.admin,
        json={
            "academic_year_id": fees.year["id"],
            "cells": [{"grade_level_id": 999, "fee_type_id": 998, "amount": 1}],
        },
    )

    assert field_codes(response) == {
        ("cells.0.grade_level_id", "not_found"),
        ("cells.0.fee_type_id", "not_found"),
    }


def test_copying_keeps_cells_the_target_already_has(client: TestClient, fees: Fees) -> None:
    fees.save(fees.year, (fees.g7, fees.tuition, 500), (fees.g8, fees.tuition, 600))
    fees.save(fees.next, (fees.g7, fees.tuition, 700))

    response = client.post(
        f"{PLANS}/copy",
        headers=fees.admin,
        json={"from_year_id": fees.year["id"], "to_year_id": fees.next["id"]},
    )

    assert response.json() == {"copied": 1, "skipped": 1}
    plan = client.get(
        PLANS, headers=fees.admin, params={"academic_year_id": fees.next["id"]}
    ).json()
    assert sorted(c["amount"] for c in plan["cells"]) == [600, 700]


def test_copying_to_the_same_year_is_refused(client: TestClient, fees: Fees) -> None:
    response = client.post(
        f"{PLANS}/copy",
        headers=fees.admin,
        json={"from_year_id": fees.year["id"], "to_year_id": fees.year["id"]},
    )

    assert ("to_year_id", "same_year") in field_codes(response)


def test_a_closed_years_plan_does_not_change(client: TestClient, fees: Fees) -> None:
    old = create_year(client, fees.admin, Y1404)
    client.post(f"{YEARS}/{old['id']}/close", headers=fees.admin)

    assert error_code(fees.save(old, (fees.g7, fees.tuition, 1))) == "year_closed"


# --- discounts --------------------------------------------------------------------------------


def test_a_discount_records_its_approver(
    client: TestClient, fees: Fees, db_session: Session
) -> None:
    response = client.post(
        fees.discounts(),
        headers=fees.admin,
        json={
            "fee_type_id": fees.tuition["id"],
            "kind": "percent",
            "value": 25,
            "reason": "Sibling",
            "valid_from": "2026-04-01",
            "valid_to": "2026-12-31",
        },
    )

    assert response.status_code == 201, response.text
    discount = response.json()
    admin = db_session.scalars(select(User).where(User.username == "as-admin")).one()
    assert (discount["value"], discount["fee_type_name"], discount["approved_by"]) == (
        25,
        "Tuition",
        admin.full_name,
    )
    listed = client.get(fees.discounts(), headers=fees.admin).json()
    assert [d["reason"] for d in listed["items"]] == ["Sibling"]


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ({"kind": "percent", "value": 0}, ("value", "out_of_range")),
        ({"kind": "percent", "value": 101}, ("value", "out_of_range")),
        ({"kind": "fixed", "value": 0}, ("value", "out_of_range")),
        ({"kind": "fixed", "value": -5}, ("value", "out_of_range")),
        (
            {"kind": "fixed", "value": 100, "valid_from": "2026-05-01", "valid_to": "2026-04-30"},
            ("valid_to", "end_before_start"),
        ),
        ({"kind": "fixed", "value": 100, "fee_type_id": 999}, ("fee_type_id", "not_found")),
    ],
)
def test_bad_discounts_are_refused(
    client: TestClient, fees: Fees, body: dict[str, Any], expected: tuple[str, str]
) -> None:
    response = client.post(fees.discounts(), headers=fees.admin, json={"reason": "Test", **body})

    assert response.status_code == 422
    assert expected in field_codes(response)


def test_a_fixed_discount_for_every_fee_type(client: TestClient, fees: Fees) -> None:
    response = client.post(
        fees.discounts(),
        headers=fees.admin,
        json={"kind": "fixed", "value": 200, "reason": "Staff child"},
    )

    assert (response.json()["fee_type_id"], response.json()["fee_type_name"]) == (None, None)


def test_changing_a_discount_makes_the_editor_its_approver(
    client: TestClient, headers: H, fees: Fees, db_session: Session
) -> None:
    created = client.post(
        fees.discounts(),
        headers=fees.admin,
        json={"kind": "percent", "value": 10, "reason": "Need"},
    ).json()
    accountant = db_session.scalars(select(User).where(User.username == "as-accountant")).one()

    changed = client.patch(
        f"/api/v1/discounts/{created['id']}", headers=headers[Role.ACCOUNTANT], json={"value": 20}
    )
    too_much = client.patch(
        f"/api/v1/discounts/{created['id']}", headers=headers[Role.ACCOUNTANT], json={"value": 120}
    )

    assert (changed.json()["value"], changed.json()["approved_by"]) == (20, accountant.full_name)
    assert ("value", "out_of_range") in field_codes(too_much)
    assert (
        client.delete(f"/api/v1/discounts/{created['id']}", headers=fees.admin).status_code == 204
    )


def test_changing_a_plan_or_discount_never_alters_issued_invoices(
    client: TestClient, fees: Fees
) -> None:
    fees.save(fees.year, (fees.g7, fees.tuition, 1000))
    discount = client.post(
        fees.discounts(),
        headers=fees.admin,
        json={"fee_type_id": fees.tuition["id"], "kind": "percent", "value": 10, "reason": "Need"},
    ).json()
    issued = client.post(
        "/api/v1/invoices",
        headers=fees.admin,
        json={
            "enrollment_id": fees.ali["id"],
            "due_date": "2027-01-10",
            "lines": [{"fee_type_id": fees.tuition["id"]}],
        },
    ).json()

    fees.save(fees.year, (fees.g7, fees.tuition, 5000))
    client.patch(f"/api/v1/discounts/{discount['id']}", headers=fees.admin, json={"value": 50})
    after = client.get(f"/api/v1/invoices/{issued['id']}", headers=fees.admin).json()

    assert (issued["total"], issued["lines"][0]["discount_amount"]) == (900, 100)
    assert after["lines"] == issued["lines"]
    assert (after["subtotal"], after["discount_total"], after["total"]) == (1000, 100, 900)


# --- rule 28 ----------------------------------------------------------------------------------


def test_the_registrar_reads_but_cannot_change(client: TestClient, headers: H, fees: Fees) -> None:
    registrar = headers[Role.REGISTRAR]

    assert client.get(TYPES, headers=registrar).status_code == 200
    assert (
        client.get(
            PLANS, headers=registrar, params={"academic_year_id": fees.year["id"]}
        ).status_code
        == 200
    )
    assert client.get(fees.discounts(), headers=registrar).status_code == 200
    assert (
        client.post(
            TYPES, headers=registrar, json={"name": "X", "code": "X", "frequency": "term"}
        ).status_code
        == 403
    )
    assert (
        fees.client.put(
            PLANS, headers=registrar, json={"academic_year_id": fees.year["id"], "cells": []}
        ).status_code
        == 403
    )
    assert (
        client.post(
            fees.discounts(), headers=registrar, json={"kind": "fixed", "value": 1, "reason": "x"}
        ).status_code
        == 403
    )


def test_teachers_see_no_fees(client: TestClient, headers: H, fees: Fees) -> None:
    teacher = headers[Role.TEACHER]

    assert client.get(TYPES, headers=teacher).status_code == 403
    assert client.get(fees.discounts(), headers=teacher).status_code == 403
    assert client.get(TYPES).status_code == 401


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("get", f"{TYPES}/9999", None),
        ("patch", f"{TYPES}/9999", {"name": "X"}),
        ("delete", f"{TYPES}/9999", None),
        ("get", "/api/v1/enrollments/9999/discounts", None),
        (
            "post",
            "/api/v1/enrollments/9999/discounts",
            {"kind": "fixed", "value": 1, "reason": "x"},
        ),
        ("patch", "/api/v1/discounts/9999", {"value": 1}),
        ("delete", "/api/v1/discounts/9999", None),
    ],
)
def test_unknown_ids_are_404(
    client: TestClient, fees: Fees, method: str, path: str, body: Any
) -> None:
    response = client.request(method, path, headers=fees.admin, json=body)

    assert (response.status_code, error_code(response)) == (404, "not_found")


def test_a_plan_for_an_unknown_year_is_422(client: TestClient, fees: Fees) -> None:
    response = client.get(PLANS, headers=fees.admin, params={"academic_year_id": 999})

    assert ("academic_year_id", "not_found") in field_codes(response)
