"""Year-end promotion rules (FR-PRO-1, FR-PRO-3), as pure functions (no database).

A student's effective outcome is the final outcome after the retake when there is one, else the
computed (or overridden) outcome.
"""

from collections.abc import Sequence
from enum import StrEnum


class Action(StrEnum):
    PROMOTE = "promote"
    RETAIN = "retain"
    GRADUATE = "graduate"
    NONE = "none"


class Reason(StrEnum):
    """Why a student gets no action by default."""

    NO_RESULT = "no_result"
    UNRESOLVED = "unresolved"  # conditional, retake not applied


def effective_outcome(outcome: str | None, final_outcome: str | None) -> str | None:
    return final_outcome or outcome


def decide(
    outcome: str | None, final_outcome: str | None, *, last_grade: bool
) -> tuple[Action, Reason | None]:
    """Pass → promote (graduate from the last grade); fail or deprived → retain; conditional
    without a final outcome → unresolved; no result → nothing."""
    effective = effective_outcome(outcome, final_outcome)
    if effective is None:
        return Action.NONE, Reason.NO_RESULT
    if effective == "conditional":
        return Action.NONE, Reason.UNRESOLVED
    if effective == "pass":
        return (Action.GRADUATE if last_grade else Action.PROMOTE), None
    return Action.RETAIN, None


def suggest_section(name: str, candidates: Sequence[tuple[int, str]]) -> int | None:
    """The section of the same name, else the first by name, else none."""
    for section_id, candidate in candidates:
        if candidate == name:
            return section_id
    ordered = sorted(candidates, key=lambda c: (c[1], c[0]))
    return ordered[0][0] if ordered else None
