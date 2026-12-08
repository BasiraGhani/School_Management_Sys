"""Spreading a payment over a student's open invoices (FR-PAY-1, ARCHITECTURE.md §11), as pure
functions.

By default the amount goes to the invoice with the oldest due date first (equal due dates by
invoice id), each taking at most its balance, until the amount is used up. A cashier may instead
say how much goes to each invoice; `check` then lists what is wrong with that choice.
"""

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class OpenInvoice:
    id: int
    due_date: dt.date
    balance: int


@dataclass(frozen=True)
class Allocation:
    invoice_id: int
    amount: int


@dataclass(frozen=True)
class Problem:
    """`index` is the position in the manual allocation, or None for the allocation as a whole.
    Codes: `not_open` (not one of the student's open invoices), `duplicate`, `exceeds_balance`,
    `sum_mismatch` (the amounts do not add up to the payment)."""

    index: int | None
    field: str
    code: str


def outstanding(invoices: Sequence[OpenInvoice]) -> int:
    return sum(i.balance for i in invoices)


def oldest_first(amount: int, invoices: Sequence[OpenInvoice]) -> list[Allocation]:
    """At most `amount`, oldest due date first; invoices with nothing left to pay are skipped."""
    result: list[Allocation] = []
    left = amount
    for invoice in sorted(invoices, key=lambda i: (i.due_date, i.id)):
        if left <= 0:
            break
        share = min(left, invoice.balance)
        if share > 0:
            result.append(Allocation(invoice.id, share))
            left -= share
    return result


def check(
    amount: int, invoices: Sequence[OpenInvoice], manual: Sequence[Allocation]
) -> list[Problem]:
    """Problems with a manual allocation of `amount`; an empty list means it can be used."""
    balances = {i.id: i.balance for i in invoices}
    problems: list[Problem] = []
    seen: set[int] = set()
    for index, a in enumerate(manual):
        if a.invoice_id not in balances:
            problems.append(Problem(index, "invoice_id", "not_open"))
        elif a.invoice_id in seen:
            problems.append(Problem(index, "invoice_id", "duplicate"))
        elif a.amount > balances[a.invoice_id]:
            problems.append(Problem(index, "amount", "exceeds_balance"))
        seen.add(a.invoice_id)
    if sum(a.amount for a in manual) != amount:
        problems.append(Problem(None, "allocations", "sum_mismatch"))
    return problems
