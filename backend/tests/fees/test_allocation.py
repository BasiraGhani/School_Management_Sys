"""Spreading a payment over open invoices (P7-03)."""

import datetime as dt

import pytest

from app.modules.fees.allocation import Allocation, OpenInvoice, Problem, check, oldest_first

D = dt.date
JAN, FEB, MAR = (
    OpenInvoice(1, D(2026, 1, 10), 1000),
    OpenInvoice(2, D(2026, 2, 10), 1000),
    OpenInvoice(3, D(2026, 3, 10), 500),
)


def shares(allocations: list[Allocation]) -> list[tuple[int, int]]:
    return [(a.invoice_id, a.amount) for a in allocations]


@pytest.mark.parametrize(
    ("amount", "expected"),
    [
        (1000, [(1, 1000)]),  # exact
        (400, [(1, 400)]),  # partial
        (2300, [(1, 1000), (2, 1000), (3, 300)]),  # across several
        (2500, [(1, 1000), (2, 1000), (3, 500)]),  # everything
    ],
)
def test_oldest_due_date_first(amount: int, expected: list[tuple[int, int]]) -> None:
    assert shares(oldest_first(amount, [MAR, FEB, JAN])) == expected


def test_equal_due_dates_go_by_invoice_id() -> None:
    a, b = OpenInvoice(7, D(2026, 1, 10), 300), OpenInvoice(4, D(2026, 1, 10), 300)

    assert shares(oldest_first(500, [a, b])) == [(4, 300), (7, 200)]


def test_part_paid_invoices_take_only_their_balance_and_settled_ones_nothing() -> None:
    part = OpenInvoice(5, D(2026, 1, 10), 250)
    settled = OpenInvoice(6, D(2026, 1, 1), 0)

    assert shares(oldest_first(400, [part, settled, FEB])) == [(5, 250), (2, 150)]


def test_a_good_manual_allocation_has_no_problems() -> None:
    assert check(1200, [JAN, FEB], [Allocation(2, 1000), Allocation(1, 200)]) == []


@pytest.mark.parametrize(
    ("amount", "manual", "expected"),
    [
        (500, [Allocation(9, 500)], [Problem(0, "invoice_id", "not_open")]),
        (
            600,
            [Allocation(1, 300), Allocation(1, 300)],
            [Problem(1, "invoice_id", "duplicate")],
        ),
        (600, [Allocation(3, 600)], [Problem(0, "amount", "exceeds_balance")]),
        (900, [Allocation(1, 800)], [Problem(None, "allocations", "sum_mismatch")]),
        (100, [], [Problem(None, "allocations", "sum_mismatch")]),
    ],
)
def test_bad_manual_allocations(
    amount: int, manual: list[Allocation], expected: list[Problem]
) -> None:
    assert check(amount, [JAN, FEB, MAR], manual) == expected
