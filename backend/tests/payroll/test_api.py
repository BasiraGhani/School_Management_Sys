"""Salary advances and payroll runs (P7-06).

Today is 20 Nov 2026. Month 8 of 1405 (Aqrab) runs from 23 Oct to 21 Nov 2026; month 6
(Sonbola) from 23 Aug to 22 Sep."""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.permissions import Role
from tests.academics.helpers import field_codes
from tests.auth.helpers import error_code

H = dict[Role, dict[str, str]]
RUNS = "/api/v1/payroll-runs"
NOW = datetime(2026, 11, 20, 5, 0, tzinfo=UTC)
AQRAB = {"period_year": 1405, "period_month": 8}


class Staffroom:
    """Ahmad (teacher, 20000, owes 5000 + 3000 in advances), Bibi (15000, hired 1 Oct), Nabi
    (8000, left on 20 Oct, before Aqrab)."""

    def __init__(self, client: TestClient, headers: H, move: Callable[[datetime], None]) -> None:
        self.client = client
        self.move = move
        self.admin = headers[Role.ADMIN]
        self.accountant = headers[Role.ACCOUNTANT]
        self.ahmad = self.hire("Ahmad", 20000, staff_type="teacher", hire_date="2025-01-01")
        self.bibi = self.hire("Bibi", 15000, gender="female", hire_date="2026-10-01")
        self.nabi = self.hire("Nabi", 8000, staff_type="support")
        move(datetime(2026, 10, 20, 5, 0, tzinfo=UTC))
        self.status(self.nabi, "left")
        move(NOW)
        self.advance(self.ahmad, 5000, "2026-10-01")
        self.advance(self.ahmad, 3000, "2026-11-01")

    def hire(self, name: str, salary: int, **extra: Any) -> dict[str, Any]:
        body = {
            "first_name": name,
            "gender": "male",
            "staff_type": "administrative",
            "base_salary": salary,
            **extra,
        }
        response = self.client.post("/api/v1/staff", headers=self.admin, json=body)
        assert response.status_code == 201, response.text
        result: dict[str, Any] = response.json()
        return result

    def status(self, staff: dict[str, Any], status: str) -> None:
        response = self.client.post(
            f"/api/v1/staff/{staff['id']}/status", headers=self.admin, json={"status": status}
        )
        assert response.status_code == 200, response.text

    def advance(self, staff: dict[str, Any], amount: int, on: str) -> Any:
        return self.client.post(
            f"/api/v1/staff/{staff['id']}/advances",
            headers=self.accountant,
            json={"advance_date": on, "amount": amount},
        )

    def settled(self, staff: dict[str, Any]) -> list[int]:
        items = self.client.get(
            f"/api/v1/staff/{staff['id']}/advances", headers=self.accountant
        ).json()["items"]
        return [a["settled_amount"] for a in sorted(items, key=lambda a: a["id"])]

    def create(self, **period: int) -> dict[str, Any]:
        response = self.client.post(RUNS, headers=self.accountant, json=period or AQRAB)
        assert response.status_code == 201, response.text
        result: dict[str, Any] = response.json()
        return result

    def item(self, run: dict[str, Any], staff: dict[str, Any]) -> dict[str, Any]:
        found: dict[str, Any] = next(i for i in run["items"] if i["staff_id"] == staff["id"])
        return found

    def edit(self, run: dict[str, Any], staff: dict[str, Any], **body: Any) -> Any:
        item = self.item(run, staff)
        return self.client.patch(
            f"{RUNS}/{run['id']}/items/{item['id']}", headers=self.accountant, json=body
        )

    def act(
        self, run: dict[str, Any], action: str, headers: dict[str, str] | None = None, **body: Any
    ) -> Any:
        return self.client.post(
            f"{RUNS}/{run['id']}/{action}", headers=headers or self.accountant, json=body or None
        )


@pytest.fixture
def room(client: TestClient, headers: H, frozen_clock: Callable[[datetime], None]) -> Staffroom:
    frozen_clock(NOW)
    return Staffroom(client, headers, frozen_clock)


# --- advances ---------------------------------------------------------------------------------


def test_advances_are_listed_with_what_is_outstanding(client: TestClient, room: Staffroom) -> None:
    mine = client.get(f"/api/v1/staff/{room.ahmad['id']}/advances", headers=room.accountant).json()
    everyone = client.get(
        "/api/v1/staff-advances", headers=room.accountant, params={"outstanding": True}
    ).json()

    assert [(a["advance_date"], a["amount"], a["outstanding"]) for a in mine["items"]] == [
        ("2026-11-01", 3000, 3000),
        ("2026-10-01", 5000, 5000),
    ]
    assert everyone["total"] == 2
    assert mine["items"][0]["staff_name"] == "Ahmad"
    assert mine["items"][0]["created_by"]


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ({"advance_date": "2026-11-21", "amount": 100}, ("advance_date", "in_future")),
        ({"advance_date": "2026-11-01", "amount": 0}, ("amount", "greater_than_equal")),
    ],
)
def test_bad_advances_are_refused(
    client: TestClient, room: Staffroom, body: dict[str, Any], expected: tuple[str, str]
) -> None:
    response = client.post(
        f"/api/v1/staff/{room.bibi['id']}/advances", headers=room.accountant, json=body
    )

    assert expected in field_codes(response)


# --- creating a run ---------------------------------------------------------------------------


def test_a_run_has_everyone_on_the_staff_that_month(client: TestClient, room: Staffroom) -> None:
    run = room.create()

    assert run["status"] == "draft"
    assert [
        (i["staff_name"], i["base_salary"], i["advance_deduction"], i["net_amount"])
        for i in run["items"]
    ] == [("Ahmad", 20000, 8000, 12000), ("Bibi", 15000, 0, 15000)]
    assert run["totals"] == {
        "staff": 2,
        "base_salary": 35000,
        "allowances": 0,
        "deductions": 0,
        "advance_deduction": 8000,
        "net_amount": 27000,
    }
    assert room.item(run, room.ahmad)["advances_outstanding"] == 8000


def test_staff_hired_after_the_month_are_left_out(client: TestClient, room: Staffroom) -> None:
    run = room.create(period_year=1405, period_month=6)

    assert [i["staff_name"] for i in run["items"]] == ["Ahmad", "Nabi"]


def test_the_suggested_deduction_never_makes_the_net_negative(
    client: TestClient, room: Staffroom
) -> None:
    room.advance(room.bibi, 40000, "2026-11-02")

    bibi = room.item(room.create(), room.bibi)

    assert (bibi["advance_deduction"], bibi["net_amount"]) == (15000, 0)


def test_one_run_per_month(client: TestClient, room: Staffroom) -> None:
    run = room.create()

    again = client.post(RUNS, headers=room.accountant, json=AQRAB)
    listed = client.get(RUNS, headers=room.accountant).json()["items"]

    assert (again.status_code, error_code(again)) == (409, "duplicate")
    assert again.json()["error"]["details"]["payroll_run_id"] == run["id"]
    assert [r["id"] for r in listed] == [run["id"]]


def test_later_salary_changes_do_not_reach_the_run(client: TestClient, room: Staffroom) -> None:
    run = room.create()
    client.patch(
        f"/api/v1/staff/{room.bibi['id']}", headers=room.admin, json={"base_salary": 99000}
    )

    client.post(f"{RUNS}/{run['id']}/refresh", headers=room.accountant)
    shown = client.get(f"{RUNS}/{run['id']}", headers=room.accountant).json()

    assert room.item(shown, room.bibi)["base_salary"] == 15000


# --- items ------------------------------------------------------------------------------------


def test_editing_an_item(client: TestClient, room: Staffroom) -> None:
    run = room.create()

    response = room.edit(
        run, room.ahmad, allowances=2000, deductions=500, advance_deduction=3000, note="Bonus"
    )

    assert response.status_code == 200, response.text
    ahmad = room.item(response.json(), room.ahmad)
    assert (ahmad["net_amount"], ahmad["note"]) == (18500, "Bonus")
    assert response.json()["totals"]["net_amount"] == 18500 + 15000


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ({"advance_deduction": 8001}, ("advance_deduction", "exceeds_outstanding")),
        ({"deductions": 12001}, ("net_amount", "negative_net")),
        ({"allowances": None}, ("allowances", "required")),
        ({"allowances": -1}, ("allowances", "greater_than_equal")),
    ],
)
def test_bad_item_edits_are_refused(
    client: TestClient, room: Staffroom, body: dict[str, Any], expected: tuple[str, str]
) -> None:
    response = room.edit(room.create(), room.ahmad, **body)

    assert response.status_code == 422
    assert expected in field_codes(response)


def test_bibi_cannot_have_an_advance_deducted_she_does_not_owe(
    client: TestClient, room: Staffroom
) -> None:
    response = room.edit(room.create(), room.bibi, advance_deduction=1)

    assert ("advance_deduction", "exceeds_outstanding") in field_codes(response)


# --- refresh ----------------------------------------------------------------------------------


def test_refresh_adds_new_staff_and_drops_those_who_left(
    client: TestClient, room: Staffroom
) -> None:
    run = room.create()
    room.edit(run, room.ahmad, allowances=1000)
    room.hire("Zarif", 9000)
    room.move(datetime(2026, 10, 22, 5, 0, tzinfo=UTC))
    room.status(room.bibi, "left")  # left on 22 Oct, before Aqrab began
    room.move(NOW)

    response = client.post(f"{RUNS}/{run['id']}/refresh", headers=room.accountant)

    assert response.status_code == 200, response.text
    result = response.json()
    assert (result["added"], result["removed"]) == (1, 1)
    assert [(i["staff_name"], i["allowances"]) for i in result["run"]["items"]] == [
        ("Ahmad", 1000),
        ("Zarif", 0),
    ]


# --- finalise, reopen, pay --------------------------------------------------------------------


def test_finalising_settles_advances_and_locks_the_run(client: TestClient, room: Staffroom) -> None:
    run = room.create()
    room.edit(run, room.ahmad, advance_deduction=6000)

    response = room.act(run, "finalize")

    assert response.status_code == 200, response.text
    final = response.json()
    assert (final["status"], bool(final["finalized_by"]), bool(final["finalized_at"])) == (
        "finalized",
        True,
        True,
    )
    assert room.settled(room.ahmad) == [5000, 1000]
    assert room.item(final, room.ahmad)["advances_outstanding"] == 2000
    locked = room.edit(run, room.ahmad, allowances=1)
    assert (locked.status_code, error_code(locked)) == (409, "payroll_locked")
    assert error_code(room.act(run, "refresh")) == "payroll_locked"
    assert error_code(room.act(run, "finalize")) == "invalid_transition"


def test_reopening_gives_the_advances_back_exactly(client: TestClient, room: Staffroom) -> None:
    earlier = room.create(period_year=1405, period_month=7)
    room.edit(earlier, room.ahmad, advance_deduction=1500)
    room.act(earlier, "finalize")
    assert room.settled(room.ahmad) == [1500, 0]
    run = room.create()
    room.edit(run, room.ahmad, advance_deduction=4500)
    room.act(run, "finalize")
    assert room.settled(room.ahmad) == [5000, 1000]

    by_accountant = room.act(run, "reopen")
    reopened = room.act(run, "reopen", headers=room.admin)

    assert (by_accountant.status_code, error_code(by_accountant)) == (403, "forbidden")
    assert reopened.status_code == 200, reopened.text
    assert (reopened.json()["status"], reopened.json()["finalized_by"]) == ("draft", None)
    assert room.settled(room.ahmad) == [1500, 0]
    assert room.edit(run, room.ahmad, allowances=100).status_code == 200


def test_finalising_checks_what_is_still_owed(client: TestClient, room: Staffroom) -> None:
    first = room.create(period_year=1405, period_month=7)
    second = room.create()  # both suggest deducting all 8000
    room.act(first, "finalize")

    response = room.act(second, "finalize")

    assert (response.status_code, error_code(response)) == (409, "exceeds_outstanding")
    assert response.json()["error"]["details"]["items"] == [
        {"staff_id": room.ahmad["id"], "name": "Ahmad", "outstanding": 0}
    ]
    assert room.settled(room.ahmad) == [5000, 3000]


def test_paying_a_run(client: TestClient, room: Staffroom) -> None:
    run = room.create()
    body = {"paid_on": "2026-11-20", "payment_method": "bank"}

    too_early = room.act(run, "pay", **body)
    room.act(run, "finalize")
    future = room.act(run, "pay", paid_on="2026-11-21", payment_method="bank")
    paid = room.act(run, "pay", **body)
    reopen = room.act(run, "reopen", headers=room.admin)
    edit = room.edit(run, room.ahmad, allowances=1)

    assert error_code(too_early) == "invalid_transition"
    assert ("paid_on", "in_future") in field_codes(future)
    assert paid.status_code == 200, paid.text
    assert (paid.json()["status"], paid.json()["paid_on"], paid.json()["payment_method"]) == (
        "paid",
        "2026-11-20",
        "bank",
    )
    assert (reopen.status_code, error_code(reopen)) == (409, "invalid_transition")
    assert error_code(edit) == "payroll_locked"
    assert room.settled(room.ahmad) == [5000, 3000]


# --- rule 28 ----------------------------------------------------------------------------------


@pytest.mark.parametrize("role", [Role.REGISTRAR, Role.TEACHER])
def test_only_payroll_staff_see_payroll(
    client: TestClient, headers: H, room: Staffroom, role: Role
) -> None:
    run = room.create()
    other = headers[role]

    for response in (
        client.get(RUNS, headers=other),
        client.get(f"{RUNS}/{run['id']}", headers=other),
        client.post(RUNS, headers=other, json={"period_year": 1405, "period_month": 9}),
        client.post(f"{RUNS}/{run['id']}/finalize", headers=other),
        client.get("/api/v1/staff-advances", headers=other),
        client.get(f"/api/v1/staff/{room.ahmad['id']}/advances", headers=other),
        client.post(
            f"/api/v1/staff/{room.ahmad['id']}/advances",
            headers=other,
            json={"advance_date": "2026-11-01", "amount": 1},
        ),
    ):
        assert (response.status_code, error_code(response)) == (403, "forbidden")


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("get", f"{RUNS}/9999", None),
        ("post", f"{RUNS}/9999/finalize", None),
        ("post", f"{RUNS}/9999/refresh", None),
        ("patch", f"{RUNS}/9999/items/1", {"allowances": 1}),
        ("get", "/api/v1/staff/9999/advances", None),
        ("post", "/api/v1/staff/9999/advances", {"advance_date": "2026-11-01", "amount": 1}),
    ],
)
def test_unknown_ids_are_404(
    client: TestClient, room: Staffroom, method: str, path: str, body: Any
) -> None:
    response = client.request(method, path, headers=room.accountant, json=body)

    assert (response.status_code, error_code(response)) == (404, "not_found")


def test_an_unknown_item_of_a_real_run_is_404(client: TestClient, room: Staffroom) -> None:
    run = room.create()

    response = client.patch(
        f"{RUNS}/{run['id']}/items/9999", headers=room.accountant, json={"allowances": 1}
    )

    assert (response.status_code, error_code(response)) == (404, "not_found")
