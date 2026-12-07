"""Payroll arithmetic and advance settlement (P7-06)."""

import pytest

from app.modules.payroll.rules import Advance, net, outstanding, settle, unsettle


def test_net() -> None:
    assert net(20000, 2000, 500, 3000) == 18500
    assert net(5000, 0, 0, 5000) == 0
    assert net(5000, 0, 1000, 5000) == -1000  # the service refuses this


@pytest.mark.parametrize(
    ("advances", "amount", "expected"),
    [
        ([Advance(5000, 0), Advance(3000, 0)], 0, [0, 0]),
        ([Advance(5000, 0), Advance(3000, 0)], 5000, [5000, 0]),  # exactly the oldest
        ([Advance(5000, 0), Advance(3000, 0)], 6000, [5000, 1000]),  # across two
        ([Advance(5000, 0), Advance(3000, 0)], 8000, [5000, 3000]),  # everything
        ([Advance(5000, 4000), Advance(3000, 0)], 1500, [5000, 500]),  # part-settled oldest
        ([Advance(5000, 5000), Advance(3000, 0)], 3000, [5000, 3000]),  # settled one skipped
    ],
)
def test_settle_takes_from_the_oldest(
    advances: list[Advance], amount: int, expected: list[int]
) -> None:
    assert settle(advances, amount) == expected


@pytest.mark.parametrize(
    ("advances", "amount", "expected"),
    [
        ([Advance(5000, 5000), Advance(3000, 1000)], 1000, [5000, 0]),
        ([Advance(5000, 5000), Advance(3000, 1000)], 1500, [4500, 0]),
        ([Advance(5000, 5000), Advance(3000, 3000)], 8000, [0, 0]),
        ([Advance(5000, 2000), Advance(3000, 0)], 0, [2000, 0]),
    ],
)
def test_unsettle_gives_back_from_the_newest(
    advances: list[Advance], amount: int, expected: list[int]
) -> None:
    assert unsettle(advances, amount) == expected


@pytest.mark.parametrize("first", [0, 1200, 4999, 5000, 7000])
@pytest.mark.parametrize("second", [0, 1, 800, 3000])
def test_unsettling_restores_the_state_before(first: int, second: int) -> None:
    advances = [Advance(5000, 0), Advance(3000, 0), Advance(2000, 0)]
    after_first = [
        Advance(a.amount, s) for a, s in zip(advances, settle(advances, first), strict=True)
    ]
    after_second = settle(after_first, second)
    back = unsettle(
        [Advance(a.amount, s) for a, s in zip(advances, after_second, strict=True)], second
    )

    assert back == [a.settled for a in after_first]
    assert outstanding(after_first) == 10000 - first


def test_amounts_outside_the_balance_are_errors() -> None:
    advances = [Advance(5000, 1000)]

    with pytest.raises(ValueError):
        settle(advances, 4001)
    with pytest.raises(ValueError):
        settle(advances, -1)
    with pytest.raises(ValueError):
        unsettle(advances, 1001)
