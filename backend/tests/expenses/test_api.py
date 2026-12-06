"""Expense categories and expenses (P7-05). Today is Friday 20 Nov 2026, 09:30 in Kabul."""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import AuditAction, AuditLog
from app.core.permissions import Role
from tests.academics.helpers import field_codes
from tests.auth.helpers import error_code

H = dict[Role, dict[str, str]]
CATEGORIES = "/api/v1/expense-categories"
EXPENSES = "/api/v1/expenses"
NOW = datetime(2026, 11, 20, 5, 0, tzinfo=UTC)
TODAY = "2026-11-20"


class Office:
    """Categories Rent and Stationery; the accountant enters expenses."""

    def __init__(self, client: TestClient, headers: H, move: Callable[[datetime], None]) -> None:
        self.client = client
        self.move = move
        self.admin = headers[Role.ADMIN]
        self.accountant = headers[Role.ACCOUNTANT]
        self.rent = self.category("Rent")
        self.stationery = self.category("Stationery")

    def category(self, name: str) -> dict[str, Any]:
        response = self.client.post(CATEGORIES, headers=self.admin, json={"name": name})
        assert response.status_code == 201, response.text
        result: dict[str, Any] = response.json()
        return result

    def body(self, **extra: Any) -> dict[str, Any]:
        return {
            "expense_date": TODAY,
            "category_id": self.rent["id"],
            "amount": 15000,
            "payee": "Haji Rahim",
            "description": "Rent for Qaws",
            **extra,
        }

    def enter(self, headers: dict[str, str] | None = None, **extra: Any) -> dict[str, Any]:
        response = self.client.post(
            EXPENSES, headers=headers or self.accountant, json=self.body(**extra)
        )
        assert response.status_code == 201, response.text
        result: dict[str, Any] = response.json()
        return result

    def edit(
        self, expense: dict[str, Any], headers: dict[str, str] | None = None, **body: Any
    ) -> Any:
        return self.client.patch(
            f"{EXPENSES}/{expense['id']}", headers=headers or self.accountant, json=body
        )

    def void(self, expense: dict[str, Any], reason: str = "Entered twice") -> Any:
        return self.client.post(
            f"{EXPENSES}/{expense['id']}/void", headers=self.admin, json={"reason": reason}
        )


@pytest.fixture
def office(client: TestClient, headers: H, frozen_clock: Callable[[datetime], None]) -> Office:
    frozen_clock(NOW)
    return Office(client, headers, frozen_clock)


# --- categories -------------------------------------------------------------------------------


def test_categories_have_unique_names(client: TestClient, office: Office) -> None:
    duplicate = client.post(CATEGORIES, headers=office.admin, json={"name": "Rent"})
    renamed = client.patch(
        f"{CATEGORIES}/{office.stationery['id']}", headers=office.admin, json={"name": "Rent"}
    )
    listed = client.get(CATEGORIES, headers=office.accountant).json()["items"]

    assert (duplicate.status_code, error_code(duplicate)) == (409, "duplicate")
    assert error_code(renamed) == "duplicate"
    assert [c["name"] for c in listed] == ["Rent", "Stationery"]


def test_a_used_category_is_deactivated_not_deleted(client: TestClient, office: Office) -> None:
    office.enter()

    refused = client.delete(f"{CATEGORIES}/{office.rent['id']}", headers=office.admin)
    deactivated = client.patch(
        f"{CATEGORIES}/{office.rent['id']}", headers=office.admin, json={"is_active": False}
    )
    unused = client.delete(f"{CATEGORIES}/{office.stationery['id']}", headers=office.admin)
    new_on_inactive = client.post(EXPENSES, headers=office.accountant, json=office.body())

    assert (refused.status_code, error_code(refused)) == (409, "has_dependents")
    assert deactivated.json()["is_active"] is False
    assert unused.status_code == 204
    assert ("category_id", "inactive") in field_codes(new_on_inactive)
    active = client.get(CATEGORIES, headers=office.admin, params={"active": True}).json()
    assert active["items"] == []


def test_a_category_name_is_required(client: TestClient, office: Office) -> None:
    blank = client.post(CATEGORIES, headers=office.admin, json={"name": "  "})
    null = client.patch(
        f"{CATEGORIES}/{office.rent['id']}", headers=office.admin, json={"name": None}
    )

    assert blank.status_code == 422
    assert ("name", "required") in field_codes(null)


# --- expenses ---------------------------------------------------------------------------------


def test_an_expense_is_recorded_and_audited(
    client: TestClient, office: Office, db_session: Session
) -> None:
    expense = office.enter(reference=" ", payee="")

    assert (expense["amount"], expense["category_name"], expense["status"]) == (
        15000,
        "Rent",
        "valid",
    )
    assert (expense["payee"], expense["reference"], expense["editable"]) == (None, None, True)
    assert expense["created_by"]
    log = db_session.scalars(
        select(AuditLog).where(
            AuditLog.entity_type == "expense", AuditLog.entity_id == expense["id"]
        )
    ).one()
    assert log.action == AuditAction.CREATE
    shown = client.get(f"{EXPENSES}/{expense['id']}", headers=office.admin).json()
    assert shown["editable"] is False  # the admin did not enter it


@pytest.mark.parametrize(
    ("extra", "expected"),
    [
        ({"amount": 0}, ("amount", "greater_than_equal")),
        ({"amount": -50}, ("amount", "greater_than_equal")),
        ({"amount": 12.5}, ("amount", "int_from_float")),
        ({"expense_date": "2026-11-21"}, ("expense_date", "in_future")),
        ({"description": ""}, ("description", "string_too_short")),
        ({"category_id": 9999}, ("category_id", "not_found")),
    ],
)
def test_bad_expenses_are_refused(
    client: TestClient, office: Office, extra: dict[str, Any], expected: tuple[str, str]
) -> None:
    response = client.post(EXPENSES, headers=office.accountant, json=office.body(**extra))

    assert response.status_code == 422
    assert expected in field_codes(response)


def test_the_creator_edits_on_the_day_of_entry(client: TestClient, office: Office) -> None:
    expense = office.enter()
    office.move(datetime(2026, 11, 20, 19, 0, tzinfo=UTC))  # 23:30 in Kabul, same day

    response = office.edit(expense, amount=14000, category_id=office.stationery["id"], payee=None)

    assert response.status_code == 200, response.text
    assert (response.json()["amount"], response.json()["category_name"]) == (14000, "Stationery")
    assert response.json()["payee"] is None


def test_editing_after_the_entry_day_points_to_void(client: TestClient, office: Office) -> None:
    expense = office.enter(expense_date="2026-11-19")
    office.move(datetime(2026, 11, 20, 20, 0, tzinfo=UTC))  # 00:30 on the 21st in Kabul

    response = office.edit(expense, amount=1)

    assert (response.status_code, error_code(response)) == (403, "edit_window_closed")
    assert "void" in response.json()["error"]["message"]
    assert response.json()["error"]["details"]["entered_on"] == TODAY
    shown = client.get(f"{EXPENSES}/{expense['id']}", headers=office.accountant).json()
    assert shown["editable"] is False


def test_only_the_creator_edits(client: TestClient, office: Office) -> None:
    expense = office.enter()

    response = office.edit(expense, headers=office.admin, amount=1)

    assert (response.status_code, error_code(response)) == (403, "edit_window_closed")


def test_an_edit_keeps_the_rules(client: TestClient, office: Office) -> None:
    expense = office.enter()

    assert ("amount", "greater_than_equal") in field_codes(office.edit(expense, amount=0))
    assert ("amount", "required") in field_codes(office.edit(expense, amount=None))
    assert ("category_id", "not_found") in field_codes(office.edit(expense, category_id=9999))
    assert ("expense_date", "in_future") in field_codes(
        office.edit(expense, expense_date="2027-01-01")
    )


# --- void -------------------------------------------------------------------------------------


def test_a_void_needs_a_reason_and_keeps_the_row(client: TestClient, office: Office) -> None:
    expense = office.enter()

    no_reason = client.post(f"{EXPENSES}/{expense['id']}/void", headers=office.admin, json={})
    blank = office.void(expense, reason="   ")
    voided = office.void(expense)
    twice = office.void(expense)
    edit = office.edit(expense, amount=1)

    assert ("reason", "missing") in field_codes(no_reason)
    assert blank.status_code == 422
    assert voided.status_code == 200
    assert (voided.json()["status"], voided.json()["void_reason"]) == ("void", "Entered twice")
    assert voided.json()["voided_by"]
    assert (twice.status_code, error_code(twice)) == (409, "invalid_transition")
    assert (edit.status_code, error_code(edit)) == (409, "invalid_transition")


# --- list -------------------------------------------------------------------------------------


def test_filters(client: TestClient, office: Office) -> None:
    rent = office.enter(expense_date="2026-11-01")
    paper = office.enter(expense_date="2026-11-15", category_id=office.stationery["id"], amount=900)
    old = office.enter(expense_date="2026-10-01")
    office.void(old)

    def ids(**params: Any) -> list[int]:
        items = client.get(EXPENSES, headers=office.accountant, params=params).json()["items"]
        return [e["id"] for e in items]

    assert ids() == [paper["id"], rent["id"], old["id"]]
    assert ids(date_from="2026-11-01", date_to="2026-11-14") == [rent["id"]]
    assert ids(category_id=office.stationery["id"]) == [paper["id"]]
    assert ids(status="void") == [old["id"]]
    assert ids(status="valid", category_id=office.rent["id"]) == [rent["id"]]


# --- rule 28 ----------------------------------------------------------------------------------


@pytest.mark.parametrize("role", [Role.REGISTRAR, Role.TEACHER])
def test_only_admin_and_accountant_manage_expenses(
    client: TestClient, headers: H, office: Office, role: Role
) -> None:
    expense = office.enter()
    other = headers[role]

    for response in (
        client.get(EXPENSES, headers=other),
        client.get(f"{EXPENSES}/{expense['id']}", headers=other),
        client.post(EXPENSES, headers=other, json=office.body()),
        client.post(f"{EXPENSES}/{expense['id']}/void", headers=other, json={"reason": "x"}),
        client.get(CATEGORIES, headers=other),
        client.post(CATEGORIES, headers=other, json={"name": "Fuel"}),
    ):
        assert (response.status_code, error_code(response)) == (403, "forbidden")
    assert client.get(EXPENSES).status_code == 401


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("get", f"{EXPENSES}/9999", None),
        ("patch", f"{EXPENSES}/9999", {"amount": 1}),
        ("post", f"{EXPENSES}/9999/void", {"reason": "x"}),
        ("get", f"{CATEGORIES}/9999", None),
        ("patch", f"{CATEGORIES}/9999", {"name": "X"}),
        ("delete", f"{CATEGORIES}/9999", None),
    ],
)
def test_unknown_ids_are_404(
    client: TestClient, office: Office, method: str, path: str, body: Any
) -> None:
    response = client.request(method, path, headers=office.admin, json=body)

    assert (response.status_code, error_code(response)) == (404, "not_found")
