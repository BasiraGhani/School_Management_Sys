"""Promotion rules, case by case. No database."""

import pytest

from app.modules.promotion.rules import Action, Reason, decide, suggest_section


@pytest.mark.parametrize(
    ("outcome", "final", "last", "expected"),
    [
        ("pass", None, False, (Action.PROMOTE, None)),
        ("pass", None, True, (Action.GRADUATE, None)),
        ("fail", None, False, (Action.RETAIN, None)),
        ("fail", None, True, (Action.RETAIN, None)),
        ("deprived", None, False, (Action.RETAIN, None)),
        ("conditional", None, False, (Action.NONE, Reason.UNRESOLVED)),
        ("conditional", "pass", False, (Action.PROMOTE, None)),
        ("conditional", "pass", True, (Action.GRADUATE, None)),
        ("conditional", "fail", False, (Action.RETAIN, None)),
        (None, None, False, (Action.NONE, Reason.NO_RESULT)),
    ],
)
def test_decide(
    outcome: str | None, final: str | None, last: bool, expected: tuple[Action, Reason | None]
) -> None:
    assert decide(outcome, final, last_grade=last) == expected


@pytest.mark.parametrize(
    ("name", "candidates", "expected"),
    [
        ("A", [(5, "B"), (4, "A")], 4),
        ("C", [(5, "B"), (4, "A")], 4),
        ("A", [], None),
    ],
)
def test_suggest_section(
    name: str, candidates: list[tuple[int, str]], expected: int | None
) -> None:
    assert suggest_section(name, candidates) == expected
