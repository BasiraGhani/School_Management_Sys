"""The results engine (ARCHITECTURE.md §10), case by case. No database."""

import pytest

from app.modules.results.engine import (
    FinalOutcome,
    Outcome,
    Rules,
    StudentInput,
    SubjectMarks,
    competition_ranks,
    compute,
    percentage_x100,
    retake_outcome,
)

RULES = Rules(
    midterm_max=40,
    final_max=60,
    subject_pass_mark=40,
    max_failed_subjects_for_conditional=2,
    max_absence_percent=25,
)


def student(
    enrollment_id: int,
    *totals: tuple[int | None, int | None],
    absence: int = 0,
    active: bool = True,
    extra: tuple[SubjectMarks, ...] = (),
) -> StudentInput:
    """Subjects 1, 2, 3… with (midterm, final) marks; None is an absence."""
    subjects = tuple(
        SubjectMarks(
            subject_id=i + 1,
            midterm=m,
            final=f,
            midterm_absent=m is None,
            final_absent=f is None,
        )
        for i, (m, f) in enumerate(totals)
    )
    return StudentInput(
        enrollment_id=enrollment_id,
        subjects=subjects + extra,
        absence_percent_x100=absence,
        active=active,
    )


PASSING = ((30, 50), (20, 30), (35, 55))  # 80, 50, 90 → all ≥ 40


def one(s: StudentInput) -> tuple[Outcome, int, int]:
    [result] = compute([s], RULES)
    return result.outcome, result.failed_subjects, result.total


@pytest.mark.parametrize(
    ("name", "case", "expected"),
    [
        ("all pass", student(1, *PASSING), (Outcome.PASS, 0, 220)),
        (
            "one failed subject → conditional",
            student(1, (30, 50), (10, 20), (35, 55)),
            (Outcome.CONDITIONAL, 1, 200),
        ),
        (
            "the limit of two failed → conditional",
            student(1, (30, 50), (10, 20), (10, 25)),
            (Outcome.CONDITIONAL, 2, 145),
        ),
        (
            "one more than the limit → fail",
            student(1, (10, 20), (10, 20), (10, 25)),
            (Outcome.FAIL, 3, 95),
        ),
        (
            "absence over the limit → deprived, even with full marks",
            student(1, (40, 60), (40, 60), (40, 60), absence=2501),
            (Outcome.DEPRIVED, 0, 300),
        ),
        (
            "absence exactly at the limit is not deprived",
            student(1, *PASSING, absence=2500),
            (Outcome.PASS, 0, 220),
        ),
        (
            "an exam absence counts as 0",
            student(1, (None, 39), *PASSING[1:]),
            (Outcome.CONDITIONAL, 1, 179),
        ),
        (
            "a pass exactly at the pass mark",
            student(1, (15, 25), *PASSING[1:]),
            (Outcome.PASS, 0, 180),
        ),
    ],
)
def test_outcomes(name: str, case: StudentInput, expected: tuple[Outcome, int, int]) -> None:
    assert one(case) == expected, name


def test_an_exam_absence_is_flagged_and_counted_as_zero() -> None:
    [result] = compute([student(1, (None, 50))], RULES)
    subject = result.subjects[0]

    assert (subject.midterm_marks, subject.midterm_absent, subject.subject_total) == (
        None,
        True,
        50,
    )


def test_a_subject_not_counting_in_the_total_is_ignored() -> None:
    art = SubjectMarks(subject_id=9, midterm=0, final=0, counts_in_total=False)
    [result] = compute([student(1, *PASSING, extra=(art,))], RULES)

    assert (result.total, result.max_total, result.failed_subjects) == (220, 300, 0)
    assert [s.subject_id for s in result.subjects] == [1, 2, 3]
    assert result.outcome == Outcome.PASS


def test_ties_share_a_rank_and_the_next_is_skipped() -> None:
    results = compute(
        [
            student(1, (40, 60), (40, 60)),  # 200
            student(2, (30, 50), (40, 60)),  # 180
            student(3, (40, 60), (40, 60)),  # 200
            student(4, (20, 30), (20, 30)),  # 100
        ],
        RULES,
    )

    assert {r.enrollment_id: r.rank for r in results} == {1: 1, 2: 3, 3: 1, 4: 4}


def test_only_passing_students_are_ranked() -> None:
    results = compute(
        [
            student(1, (40, 60), (10, 10)),  # 220 but one failed → conditional
            student(2, (30, 50), (30, 50)),  # 160, pass
            student(3, (40, 60), (40, 60), absence=3000),  # deprived
            student(4, (25, 35), (25, 35)),  # 120, pass
        ],
        RULES,
    )

    assert {r.enrollment_id: (r.outcome, r.rank) for r in results} == {
        1: (Outcome.CONDITIONAL, None),
        2: (Outcome.PASS, 1),
        3: (Outcome.DEPRIVED, None),
        4: (Outcome.PASS, 2),
    }


@pytest.mark.parametrize(
    ("total", "max_total", "expected"),
    [
        (13333, 20000, 6667),  # 66.665 % → 66.67 (half up at .005)
        (13332, 20000, 6666),  # 66.66 %
        (1, 3, 3333),  # 33.333… %
        (2, 3, 6667),  # 66.666… %
        (220, 300, 7333),
        (300, 300, 10000),
        (0, 0, 0),
    ],
)
def test_percentage_rounds_half_up(total: int, max_total: int, expected: int) -> None:
    assert percentage_x100(total, max_total) == expected


def test_the_percentage_of_a_result() -> None:
    [result] = compute([student(1, *PASSING)], RULES)

    assert (result.max_total, result.percentage_x100) == (300, 7333)


def test_withdrawn_students_are_excluded() -> None:
    results = compute([student(1, *PASSING), student(2, *PASSING, active=False)], RULES)

    assert [r.enrollment_id for r in results] == [1]


def test_an_empty_section_has_no_results() -> None:
    assert compute([], RULES) == []


def test_a_student_without_subjects() -> None:
    [result] = compute([student(1)], RULES)

    assert (result.total, result.max_total, result.percentage_x100, result.outcome) == (
        0,
        0,
        0,
        Outcome.PASS,
    )


def test_competition_ranks() -> None:
    assert competition_ranks({1: 90, 2: 95, 3: 90, 4: 80}) == {1: 2, 2: 1, 3: 2, 4: 4}
    assert competition_ranks({}) == {}


# --- retake (P6-06) ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("retakes", "expected"),
    [
        ({1: 70}, FinalOutcome.PASS),
        ({1: 40, 2: 55}, FinalOutcome.PASS),  # exactly the pass mark
        ({1: 70, 2: 39}, FinalOutcome.FAIL),  # any failure
        ({1: 70, 2: None}, FinalOutcome.FAIL),  # absent or not marked
        ({1: None}, FinalOutcome.FAIL),
    ],
)
def test_the_retake_rule(retakes: dict[int, int | None], expected: FinalOutcome) -> None:
    assert retake_outcome(retakes, RULES) == expected


def test_the_retake_rule_gives_the_same_answer_twice() -> None:
    marks: dict[int, int | None] = {1: 45, 3: 80}
    assert retake_outcome(marks, RULES) == retake_outcome(dict(marks), RULES) == FinalOutcome.PASS
