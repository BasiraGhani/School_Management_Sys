"""Invoice lines from fee plans and discounts (ARCHITECTURE.md §11), as pure functions.

Discounts on a line are applied one after another to what is left of it, in this order:
1. discounts for that fee type, then discounts for every fee type;
2. within each group, percentages before fixed amounts;
3. then by id (oldest first).
A percentage is of the amount still left, rounded half up to a whole unit; a fixed amount takes
at most what is left; so the discount never exceeds the line amount. A discount counts when it
is active and the reference date (the first day of the invoice's period, or the issue date of a
manual invoice) lies within its validity dates.
"""

import datetime as dt
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal


@dataclass(frozen=True)
class Charge:
    """A fee type's amount for the student (from the fee plan, or typed in)."""

    fee_type_id: int
    description: str
    amount: int


@dataclass(frozen=True)
class Discount:
    id: int
    fee_type_id: int | None
    kind: str  # "percent" or "fixed"
    value: int
    valid_from: dt.date | None = None
    valid_to: dt.date | None = None
    is_active: bool = True


@dataclass(frozen=True)
class Line:
    fee_type_id: int
    description: str
    amount: int
    discount_amount: int
    net_amount: int


def percent_of(amount: int, percent: int) -> int:
    """`amount * percent / 100`, rounded half up to a whole unit."""
    value = Decimal(amount * percent) / Decimal(100)
    return int(value.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def applies(discount: Discount, on: dt.date) -> bool:
    return (
        discount.is_active
        and (discount.valid_from is None or discount.valid_from <= on)
        and (discount.valid_to is None or on <= discount.valid_to)
    )


def _order(discount: Discount) -> tuple[int, int, int]:
    return (
        0 if discount.fee_type_id is not None else 1,
        0 if discount.kind == "percent" else 1,
        discount.id,
    )


def line(charge: Charge, discounts: list[Discount], on: dt.date) -> Line:
    """One invoice line: the charge less the discounts that apply to it."""
    left = charge.amount
    for d in sorted(discounts, key=_order):
        if not applies(d, on) or d.fee_type_id not in (None, charge.fee_type_id):
            continue
        cut = percent_of(left, d.value) if d.kind == "percent" else min(d.value, left)
        left -= min(cut, left)
    return Line(
        fee_type_id=charge.fee_type_id,
        description=charge.description,
        amount=charge.amount,
        discount_amount=charge.amount - left,
        net_amount=left,
    )


def lines(charges: list[Charge], discounts: list[Discount], on: dt.date) -> list[Line]:
    return [line(c, discounts, on) for c in charges]


@dataclass(frozen=True)
class Totals:
    subtotal: int
    discount_total: int
    total: int


def totals(invoice_lines: list[Line]) -> Totals:
    return Totals(
        subtotal=sum(x.amount for x in invoice_lines),
        discount_total=sum(x.discount_amount for x in invoice_lines),
        total=sum(x.net_amount for x in invoice_lines),
    )
