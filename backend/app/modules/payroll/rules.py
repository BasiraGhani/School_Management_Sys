"""Payroll arithmetic (ARCHITECTURE.md §11), as pure functions.

`net = base_salary + allowances - deductions - advance_deduction`, which must not be negative.

A staff member's advances are settled in the order they were recorded (by id), each up to its
amount, so at any time the settled amounts are "filled from the oldest": every advance before
the first one with something outstanding is fully settled, and every advance after it is not
settled at all. Settling takes from the oldest outstanding advance; unsettling gives back from
the newest settled one. Unsettling an amount therefore restores exactly the state before it was
settled, whatever other runs did in between.
"""

from collections.abc import Sequence
from dataclasses import dataclass


def net(base_salary: int, allowances: int, deductions: int, advance_deduction: int) -> int:
    return base_salary + allowances - deductions - advance_deduction


@dataclass(frozen=True)
class Advance:
    amount: int
    settled: int

    @property
    def outstanding(self) -> int:
        return self.amount - self.settled


def outstanding(advances: Sequence[Advance]) -> int:
    return sum(a.outstanding for a in advances)


def settle(advances: Sequence[Advance], amount: int) -> list[int]:
    """New settled amounts, oldest advance first. `amount` must not exceed what is outstanding."""
    if amount < 0 or amount > outstanding(advances):
        raise ValueError("amount outside 0..outstanding")
    result, left = [], amount
    for a in advances:
        share = min(left, a.outstanding)
        result.append(a.settled + share)
        left -= share
    return result


def unsettle(advances: Sequence[Advance], amount: int) -> list[int]:
    """New settled amounts after giving back `amount`, newest settled advance first."""
    if amount < 0 or amount > sum(a.settled for a in advances):
        raise ValueError("amount outside 0..settled")
    result, left = [a.settled for a in advances], amount
    for index in reversed(range(len(advances))):
        share = min(left, result[index])
        result[index] -= share
        left -= share
    return result
