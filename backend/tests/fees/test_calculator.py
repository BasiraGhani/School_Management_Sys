"""The invoice calculator, case by case. No database."""

import datetime as dt

import pytest

from app.modules.fees.calculator import Charge, Discount, line, lines, percent_of, totals

DAY = dt.date(2026, 10, 1)
TUITION = Charge(fee_type_id=1, description="Tuition", amount=1000)
BOOKS = Charge(fee_type_id=2, description="Books", amount=333)


def d(id: int, kind: str, value: int, fee_type_id: int | None = None, **extra: object) -> Discount:
    return Discount(id=id, fee_type_id=fee_type_id, kind=kind, value=value, **extra)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("amount", "percent", "expected"),
    [(333, 10, 33), (335, 10, 34), (325, 10, 33), (5, 10, 1), (4, 10, 0), (1000, 100, 1000)],
)
def test_percent_rounds_half_up(amount: int, percent: int, expected: int) -> None:
    assert percent_of(amount, percent) == expected


def test_a_percent_discount() -> None:
    result = line(BOOKS, [d(1, "percent", 15)], DAY)  # 49.95 → 50

    assert (result.amount, result.discount_amount, result.net_amount) == (333, 50, 283)


def test_a_discount_is_capped_at_the_line_amount() -> None:
    result = line(BOOKS, [d(1, "fixed", 500)], DAY)

    assert (result.discount_amount, result.net_amount) == (333, 0)


def test_a_discount_for_one_fee_type_leaves_the_others() -> None:
    result = lines([TUITION, BOOKS], [d(1, "fixed", 100, fee_type_id=1)], DAY)

    assert [(x.discount_amount, x.net_amount) for x in result] == [(100, 900), (0, 333)]


def test_a_discount_for_every_fee_type_applies_to_each_line() -> None:
    result = lines([TUITION, BOOKS], [d(1, "percent", 10)], DAY)

    assert [x.discount_amount for x in result] == [100, 33]


@pytest.mark.parametrize(
    ("extra", "counts"),
    [
        ({}, True),
        ({"valid_from": dt.date(2026, 10, 1)}, True),
        ({"valid_from": dt.date(2026, 10, 2)}, False),
        ({"valid_to": dt.date(2026, 10, 1)}, True),
        ({"valid_to": dt.date(2026, 9, 30)}, False),
        ({"is_active": False}, False),
    ],
)
def test_validity_dates_and_activity(extra: dict[str, object], counts: bool) -> None:
    result = line(TUITION, [d(1, "fixed", 100, **extra)], DAY)

    assert result.discount_amount == (100 if counts else 0)


def test_multiple_discounts_follow_the_documented_order() -> None:
    """Fee-type ones first (percent, then fixed), then general ones; each on what is left."""
    discounts = [
        d(4, "fixed", 50),  # general fixed: last
        d(3, "percent", 10),  # general percent
        d(2, "fixed", 100, fee_type_id=1),  # specific fixed
        d(1, "percent", 20, fee_type_id=1),  # specific percent: first
    ]

    result = line(TUITION, discounts, DAY)

    # 1000 → −20% = 800 → −100 = 700 → −10% = 630 → −50 = 580
    assert (result.discount_amount, result.net_amount) == (420, 580)


def test_discounts_never_take_more_than_the_line() -> None:
    result = line(BOOKS, [d(1, "percent", 100), d(2, "fixed", 50)], DAY)

    assert (result.discount_amount, result.net_amount) == (333, 0)


def test_totals() -> None:
    result = totals(lines([TUITION, BOOKS], [d(1, "fixed", 100, fee_type_id=2)], DAY))

    assert (result.subtotal, result.discount_total, result.total) == (1333, 100, 1233)


def test_no_charges_make_an_empty_invoice() -> None:
    assert totals([]) == totals(lines([], [], DAY))
