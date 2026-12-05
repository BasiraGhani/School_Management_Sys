"""The annual results rules of ARCHITECTURE.md §10, as pure functions (no database).

The service loads plain data into these classes, runs `compute()` and stores what comes back,
so every rule can be tested here directly.
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum


class Outcome(StrEnum):
    PASS = "pass"
    CONDITIONAL = "conditional"
    FAIL = "fail"
    DEPRIVED = "deprived"


class FinalOutcome(StrEnum):
    """After the retake (FR-RES-6)."""

    PASS = "pass"
    FAIL = "fail"
    DEPRIVED = "deprived"


@dataclass(frozen=True)
class Rules:
    """The assessment settings, with the maximums of the year's midterm and final exams."""

    midterm_max: int
    final_max: int
    subject_pass_mark: int
    max_failed_subjects_for_conditional: int
    max_absence_percent: int


@dataclass(frozen=True)
class SubjectMarks:
    subject_id: int
    midterm: int | None
    final: int | None
    midterm_absent: bool = False
    final_absent: bool = False
    counts_in_total: bool = True


@dataclass(frozen=True)
class StudentInput:
    enrollment_id: int
    subjects: tuple[SubjectMarks, ...]
    absence_percent_x100: int = 0
    #: Withdrawn (or otherwise not active) students get no result.
    active: bool = True


@dataclass(frozen=True)
class SubjectResult:
    subject_id: int
    midterm_marks: int | None
    final_marks: int | None
    subject_total: int
    passed: bool
    midterm_absent: bool
    final_absent: bool


@dataclass(frozen=True)
class StudentResult:
    enrollment_id: int
    total: int
    max_total: int
    percentage_x100: int
    absence_percent_x100: int
    failed_subjects: int
    outcome: Outcome
    rank: int | None
    subjects: tuple[SubjectResult, ...]


def percentage_x100(total: int, max_total: int) -> int:
    """`total / max_total * 100`, rounded half up to two decimals, as hundredths."""
    if max_total == 0:
        return 0
    value = Decimal(total * 10000) / Decimal(max_total)
    return int(value.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def subject_result(marks: SubjectMarks, rules: Rules) -> SubjectResult:
    """Midterm plus final; an exam absence (or no mark) counts as 0 and keeps its flag."""
    total = (marks.midterm or 0) + (marks.final or 0)
    return SubjectResult(
        subject_id=marks.subject_id,
        midterm_marks=marks.midterm,
        final_marks=marks.final,
        subject_total=total,
        passed=total >= rules.subject_pass_mark,
        midterm_absent=marks.midterm_absent,
        final_absent=marks.final_absent,
    )


def outcome_of(failed: int, absence_percent_x100: int, rules: Rules) -> Outcome:
    """In this order: deprived, pass, conditional, fail."""
    if absence_percent_x100 > rules.max_absence_percent * 100:
        return Outcome.DEPRIVED
    if failed == 0:
        return Outcome.PASS
    if failed <= rules.max_failed_subjects_for_conditional:
        return Outcome.CONDITIONAL
    return Outcome.FAIL


def competition_ranks(totals: dict[int, int]) -> dict[int, int]:
    """Standard competition ranking (1, 1, 3) by total, highest first."""
    ordered = sorted(totals.values(), reverse=True)
    return {key: ordered.index(total) + 1 for key, total in totals.items()}


def compute(students: list[StudentInput], rules: Rules) -> list[StudentResult]:
    """Results for the active students; subjects that do not count in the total are left out.
    Only students who pass are ranked."""
    partial = []
    for student in students:
        if not student.active:
            continue
        subjects = tuple(subject_result(m, rules) for m in student.subjects if m.counts_in_total)
        total = sum(s.subject_total for s in subjects)
        max_total = len(subjects) * (rules.midterm_max + rules.final_max)
        failed = sum(1 for s in subjects if not s.passed)
        partial.append(
            (
                student,
                subjects,
                total,
                max_total,
                failed,
                outcome_of(failed, student.absence_percent_x100, rules),
            )
        )
    ranks = competition_ranks(
        {
            s.enrollment_id: total
            for s, _, total, _, _, outcome in partial
            if outcome == Outcome.PASS
        }
    )
    return [
        StudentResult(
            enrollment_id=student.enrollment_id,
            total=total,
            max_total=max_total,
            percentage_x100=percentage_x100(total, max_total),
            absence_percent_x100=student.absence_percent_x100,
            failed_subjects=failed,
            outcome=outcome,
            rank=ranks.get(student.enrollment_id),
            subjects=subjects,
        )
        for student, subjects, total, max_total, failed, outcome in partial
    ]


def retake_outcome(retakes: dict[int, int | None], rules: Rules) -> FinalOutcome:
    """A conditional student's final outcome: each failed subject's retake mark (out of
    `midterm_max + final_max`, None when absent or not marked) replaces its total; passing every
    one is a pass, anything else a fail. Ranks do not change."""
    passed = all(mark is not None and mark >= rules.subject_pass_mark for mark in retakes.values())
    return FinalOutcome.PASS if passed else FinalOutcome.FAIL
