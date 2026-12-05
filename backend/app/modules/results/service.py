"""Annual results: load the inputs, run the engine, store the snapshot (FR-RES-1…3, FR-RES-7).
Services never commit.

Rules:
- compute needs the year's midterm and final exams and, for every subject of the grade that
  counts in the total, a locked sheet of each (409 `sheets_not_locked`, `details.sheets`);
  the maximums are the exams' `max_marks`; the students are the section's active enrollments;
- computing again replaces the section's snapshot (overrides included);
- once finalised, computing and unlocking the section's mark sheets are refused (409
  `results_finalized`) until an admin reopens the results; finalising needs results (409
  `no_results`);
- an admin may override a student's outcome with a reason (audited);
- teachers (no `students:read`) read only their sections' results (403 `out_of_scope`).
"""

from typing import Any

from sqlalchemy import Select, delete, select
from sqlalchemy.orm import Session, selectinload

from app.core import audit, clock
from app.core.audit import AuditAction
from app.core.errors import Conflict, Forbidden, NotFound
from app.core.permissions import Permission, Role
from app.core.scope import ensure_section_in_scope, is_scoped
from app.modules.academics.service import ensure_year_open
from app.modules.attendance.reports import absence_percents_x100
from app.modules.classes.models import Section
from app.modules.enrollments.models import Enrollment, EnrollmentStatus
from app.modules.exams.models import Exam, ExamKind
from app.modules.marks.models import Mark, MarkSheet, SheetStatus
from app.modules.results import engine
from app.modules.results.models import AnnualResult, AnnualResultSubject
from app.modules.results.schemas import (
    NotLockedSheet,
    ResultRead,
    SectionResults,
    SubjectResultRead,
)
from app.modules.settings.service import get_school_settings
from app.modules.students.models import Student
from app.modules.students.service import student_name
from app.modules.subjects.models import GradeSubject
from app.modules.users.models import User


def _ensure_readable(db: Session, user: User, section: Section) -> None:
    """Teachers read only their sections' results; `students:read` reaches every section."""
    if is_scoped(user, Permission.STUDENTS_READ):
        ensure_section_in_scope(db, user, section)


def is_finalized(db: Session, section_id: int) -> bool:
    return (
        db.scalars(
            select(AnnualResult.id).where(
                AnnualResult.section_id == section_id, AnnualResult.finalized_at.is_not(None)
            )
        ).first()
        is not None
    )


def ensure_not_finalized(db: Session, section_id: int) -> None:
    """409 `results_finalized` while the section's results are final."""
    if is_finalized(db, section_id):
        raise Conflict(
            "The results of this section are final; an admin must reopen them first.",
            code="results_finalized",
        )


def _require_admin(user: User, what: str) -> None:
    if Role.ADMIN not in user.roles:
        raise Forbidden(f"Only an admin can {what}.", code="forbidden")


# --- compute ----------------------------------------------------------------------------------


def _exams(db: Session, section: Section) -> dict[ExamKind, Exam]:
    return {
        e.kind: e
        for e in db.scalars(
            select(Exam).where(
                Exam.academic_year_id == section.academic_year_id,
                Exam.kind.in_([ExamKind.MIDTERM, ExamKind.FINAL]),
            )
        )
    }


def compute(db: Session, *, actor: User, section: Section) -> SectionResults:
    """Run the engine for the section and store the snapshot, replacing any earlier one."""
    ensure_year_open(section.academic_year)
    ensure_not_finalized(db, section.id)
    curriculum = list(
        db.scalars(
            select(GradeSubject)
            .where(
                GradeSubject.grade_level_id == section.grade_level_id,
                GradeSubject.counts_in_total.is_(True),
            )
            .options(selectinload(GradeSubject.subject))
            .order_by(GradeSubject.sort_order, GradeSubject.id)
        )
    )
    exams = _exams(db, section)
    sheets = {
        (s.exam_id, s.subject_id): s
        for s in db.scalars(select(MarkSheet).where(MarkSheet.section_id == section.id))
    }
    problems: list[NotLockedSheet] = []
    for kind in (ExamKind.MIDTERM, ExamKind.FINAL):
        exam = exams.get(kind)
        for item in curriculum:
            sheet = sheets.get((exam.id, item.subject_id)) if exam else None
            if sheet is None or sheet.status != SheetStatus.LOCKED:
                problems.append(
                    NotLockedSheet(
                        exam_kind=kind.value,
                        subject_id=item.subject_id,
                        subject_code=item.subject.code,
                        mark_sheet_id=sheet.id if sheet else None,
                        status=sheet.status.value if sheet else "missing",
                    )
                )
    if problems:
        raise Conflict(
            "Every midterm and final mark sheet of the section must be locked first.",
            code="sheets_not_locked",
            details={"sheets": [p.model_dump() for p in problems]},
        )
    midterm, final = exams[ExamKind.MIDTERM], exams[ExamKind.FINAL]

    enrollments = list(
        db.scalars(
            select(Enrollment).where(
                Enrollment.section_id == section.id, Enrollment.status == EnrollmentStatus.ACTIVE
            )
        )
    )
    sheet_kind = {
        sheets[(exam.id, item.subject_id)].id: (exam.kind, item.subject_id)
        for exam in (midterm, final)
        for item in curriculum
    }
    marks: dict[tuple[int, ExamKind, int], Mark] = {}
    for mark in db.scalars(select(Mark).where(Mark.mark_sheet_id.in_(list(sheet_kind)))):
        kind, subject_id = sheet_kind[mark.mark_sheet_id]
        marks[(mark.enrollment_id, kind, subject_id)] = mark
    absences = absence_percents_x100(db, [e.id for e in enrollments])

    def subject_marks(enrollment_id: int, subject_id: int) -> engine.SubjectMarks:
        m = marks.get((enrollment_id, ExamKind.MIDTERM, subject_id))
        f = marks.get((enrollment_id, ExamKind.FINAL, subject_id))
        return engine.SubjectMarks(
            subject_id=subject_id,
            midterm=m.marks_obtained if m else None,
            final=f.marks_obtained if f else None,
            midterm_absent=bool(m and m.is_absent),
            final_absent=bool(f and f.is_absent),
        )

    assessment = get_school_settings(db).assessment
    rules = engine.Rules(
        midterm_max=midterm.max_marks,
        final_max=final.max_marks,
        subject_pass_mark=assessment.subject_pass_mark,
        max_failed_subjects_for_conditional=assessment.max_failed_subjects_for_conditional,
        max_absence_percent=assessment.max_absence_percent,
    )
    results = engine.compute(
        [
            engine.StudentInput(
                enrollment_id=e.id,
                subjects=tuple(subject_marks(e.id, c.subject_id) for c in curriculum),
                absence_percent_x100=absences[e.id],
            )
            for e in enrollments
        ],
        rules,
    )

    db.execute(delete(AnnualResult).where(AnnualResult.section_id == section.id))
    now = clock.now_utc()
    for r in results:
        db.add(
            AnnualResult(
                enrollment_id=r.enrollment_id,
                section_id=section.id,
                total=r.total,
                max_total=r.max_total,
                percentage_x100=r.percentage_x100,
                absence_percent_x100=r.absence_percent_x100,
                failed_subjects=r.failed_subjects,
                outcome=r.outcome,
                rank=r.rank,
                computed_at=now,
                subjects=[
                    AnnualResultSubject(
                        subject_id=s.subject_id,
                        midterm_marks=s.midterm_marks,
                        final_marks=s.final_marks,
                        subject_total=s.subject_total,
                        passed=s.passed,
                        midterm_absent=s.midterm_absent,
                        final_absent=s.final_absent,
                    )
                    for s in r.subjects
                ],
            )
        )
    db.flush()
    outcomes: dict[str, int] = {}
    for r in results:
        outcomes[r.outcome.value] = outcomes.get(r.outcome.value, 0) + 1
    audit.record(
        db,
        actor,
        AuditAction.GENERATE,
        "section_results",
        section.id,
        f"Computed the results of {section.grade_level.name} {section.name}: "
        + (", ".join(f"{n} {o}" for o, n in outcomes.items()) or "no students"),
        {"outcomes": [None, outcomes]},
    )
    db.expire_all()
    return section_results(db, section)


# --- read -------------------------------------------------------------------------------------


def _results(section_id: int) -> Select[AnnualResult]:
    return (
        select(AnnualResult)
        .join(AnnualResult.enrollment)
        .join(Enrollment.student)
        .where(AnnualResult.section_id == section_id)
        .options(
            selectinload(AnnualResult.enrollment).selectinload(Enrollment.student),
            selectinload(AnnualResult.subjects).selectinload(AnnualResultSubject.subject),
            selectinload(AnnualResult.overrider),
        )
        .order_by(
            AnnualResult.rank.asc().nulls_last(),
            Enrollment.roll_no.asc().nulls_last(),
            Student.first_name,
            AnnualResult.id,
        )
    )


def result_read(r: AnnualResult) -> ResultRead:
    student = r.enrollment.student
    return ResultRead(
        enrollment_id=r.enrollment_id,
        student_id=student.id,
        roll_no=r.enrollment.roll_no,
        admission_no=student.admission_no,
        first_name=student.first_name,
        last_name=student.last_name,
        father_name=student.father_name,
        total=r.total,
        max_total=r.max_total,
        percentage_x100=r.percentage_x100,
        absence_percent_x100=r.absence_percent_x100,
        failed_subjects=r.failed_subjects,
        outcome=r.outcome,
        rank=r.rank,
        final_outcome=r.final_outcome,
        override_reason=r.override_reason,
        overridden_by=r.overrider.full_name if r.overrider else None,
        computed_at=r.computed_at,
        finalized_at=r.finalized_at,
        subjects=[
            SubjectResultRead(
                subject_id=s.subject_id,
                subject_code=s.subject.code,
                subject_name=s.subject.name,
                midterm_marks=s.midterm_marks,
                final_marks=s.final_marks,
                retake_marks=s.retake_marks,
                subject_total=s.subject_total,
                passed=s.passed,
                midterm_absent=s.midterm_absent,
                final_absent=s.final_absent,
            )
            for s in r.subjects
        ],
    )


def section_results(db: Session, section: Section) -> SectionResults:
    rows = list(db.scalars(_results(section.id)))
    return SectionResults(
        section_id=section.id,
        section_name=section.name,
        grade_level_name=section.grade_level.name,
        academic_year_name=section.academic_year.name,
        computed_at=rows[0].computed_at if rows else None,
        finalized_at=rows[0].finalized_at if rows else None,
        results=[result_read(r) for r in rows],
    )


def read_section(db: Session, *, user: User, section: Section) -> SectionResults:
    _ensure_readable(db, user, section)
    return section_results(db, section)


def read_result(db: Session, *, user: User, enrollment_id: int) -> ResultRead:
    enrollment = db.get(Enrollment, enrollment_id)
    if enrollment is None:
        raise NotFound("Enrollment not found.")
    result = _one(db, enrollment_id)
    _ensure_readable(db, user, result.section)
    return result_read(result)


def _one(db: Session, enrollment_id: int) -> AnnualResult:
    result = db.scalars(
        select(AnnualResult)
        .where(AnnualResult.enrollment_id == enrollment_id)
        .options(
            selectinload(AnnualResult.enrollment).selectinload(Enrollment.student),
            selectinload(AnnualResult.subjects).selectinload(AnnualResultSubject.subject),
            selectinload(AnnualResult.overrider),
            selectinload(AnnualResult.section),
        )
    ).one_or_none()
    if result is None:
        raise NotFound("No result has been computed for this enrollment.")
    return result


# --- finalise, reopen, override ---------------------------------------------------------------


def finalize(db: Session, *, actor: User, section: Section) -> SectionResults:
    ensure_year_open(section.academic_year)
    rows = list(db.scalars(select(AnnualResult).where(AnnualResult.section_id == section.id)))
    if not rows:
        raise Conflict("Compute the results before finalising them.", code="no_results")
    ensure_not_finalized(db, section.id)
    now = clock.now_utc()
    for r in rows:
        r.finalized_at = now
    db.flush()
    audit.record(
        db,
        actor,
        AuditAction.FINALIZE,
        "section_results",
        section.id,
        f"Finalised the results of {section.grade_level.name} {section.name}",
    )
    db.expire_all()
    return section_results(db, section)


def reopen(db: Session, *, actor: User, section: Section, reason: str | None) -> SectionResults:
    """Final → editable again: compute and mark-sheet unlock work again. Admins only."""
    _require_admin(actor, "reopen final results")
    ensure_year_open(section.academic_year)
    if not is_finalized(db, section.id):
        raise Conflict("These results are not final.", code="invalid_transition")
    for r in db.scalars(select(AnnualResult).where(AnnualResult.section_id == section.id)):
        r.finalized_at = None
    db.flush()
    changes: dict[str, Any] = {"finalized": [True, False]}
    if reason:
        changes["reason"] = [None, reason]
    audit.record(
        db,
        actor,
        AuditAction.UNLOCK,
        "section_results",
        section.id,
        f"Reopened the results of {section.grade_level.name} {section.name}"
        + (f": {reason}" if reason else ""),
        changes,
    )
    db.expire_all()
    return section_results(db, section)


def override(
    db: Session, *, actor: User, enrollment_id: int, outcome: engine.Outcome, reason: str
) -> ResultRead:
    """Set a student's outcome by hand, with a reason (FR-RES-7). Admins only; the rank is
    left as computed."""
    _require_admin(actor, "override a result")
    result = _one(db, enrollment_id)
    ensure_year_open(result.section.academic_year)
    before = result.outcome
    result.outcome = outcome
    result.override_reason = reason
    result.overridden_by = actor.id
    db.flush()
    audit.record(
        db,
        actor,
        AuditAction.OVERRIDE,
        "annual_result",
        result.id,
        f"Changed the outcome of {student_name(result.enrollment.student)} from {before.value} "
        f"to {outcome.value}: {reason}",
        {"outcome": [before.value, outcome.value], "reason": [None, reason]},
    )
    db.expire_all()
    return result_read(_one(db, enrollment_id))


# --- retake (P6-06) ---------------------------------------------------------------------------


def apply_retake(db: Session, *, actor: User, section: Section) -> SectionResults:
    """Store each conditional student's retake marks and final outcome (FR-RES-6).

    Needs final results (409 `results_not_final`) and, for every subject a conditional student
    failed, the retake exam's sheet locked (409 `sheets_not_locked`). Pass, fail and deprived
    results are left alone; running it again with the same marks gives the same result.
    """
    ensure_year_open(section.academic_year)
    if not is_finalized(db, section.id):
        raise Conflict("Finalise the results before applying the retake.", code="results_not_final")
    conditional = list(
        db.scalars(
            select(AnnualResult)
            .where(
                AnnualResult.section_id == section.id,
                AnnualResult.outcome == engine.Outcome.CONDITIONAL,
            )
            .options(selectinload(AnnualResult.subjects).selectinload(AnnualResultSubject.subject))
        )
    )
    failed = {s.subject_id: s.subject for r in conditional for s in r.subjects if not s.passed}
    retake = db.scalars(
        select(Exam).where(
            Exam.academic_year_id == section.academic_year_id, Exam.kind == ExamKind.RETAKE
        )
    ).one_or_none()
    sheets = (
        {
            s.subject_id: s
            for s in db.scalars(
                select(MarkSheet).where(
                    MarkSheet.exam_id == retake.id, MarkSheet.section_id == section.id
                )
            )
        }
        if retake
        else {}
    )
    problems = [
        NotLockedSheet(
            exam_kind=ExamKind.RETAKE.value,
            subject_id=subject_id,
            subject_code=subject.code,
            mark_sheet_id=sheets[subject_id].id if subject_id in sheets else None,
            status=sheets[subject_id].status.value if subject_id in sheets else "missing",
        )
        for subject_id, subject in failed.items()
        if subject_id not in sheets or sheets[subject_id].status != SheetStatus.LOCKED
    ]
    if problems:
        raise Conflict(
            "Every retake mark sheet of the section must be locked first.",
            code="sheets_not_locked",
            details={"sheets": [p.model_dump() for p in problems]},
        )

    marks = {
        (m.enrollment_id, m.sheet.subject_id): m
        for m in db.scalars(
            select(Mark)
            .where(Mark.mark_sheet_id.in_([s.id for s in sheets.values()]))
            .options(selectinload(Mark.sheet))
        )
    }
    assessment = get_school_settings(db).assessment
    rules = engine.Rules(
        midterm_max=assessment.midterm_max,
        final_max=assessment.final_max,
        subject_pass_mark=assessment.subject_pass_mark,
        max_failed_subjects_for_conditional=assessment.max_failed_subjects_for_conditional,
        max_absence_percent=assessment.max_absence_percent,
    )
    counts: dict[str, int] = {}
    for result in conditional:
        retakes: dict[int, int | None] = {}
        for subject in result.subjects:
            if subject.passed:
                continue
            mark = marks.get((result.enrollment_id, subject.subject_id))
            value = mark.marks_obtained if mark and not mark.is_absent else None
            subject.retake_marks = value
            retakes[subject.subject_id] = value
        result.final_outcome = engine.retake_outcome(retakes, rules)
        counts[result.final_outcome.value] = counts.get(result.final_outcome.value, 0) + 1
    db.flush()
    audit.record(
        db,
        actor,
        AuditAction.GENERATE,
        "section_results",
        section.id,
        f"Applied the retake to {section.grade_level.name} {section.name}: "
        + (", ".join(f"{n} {o}" for o, n in counts.items()) or "no conditional students"),
        {"final_outcomes": [None, counts]},
    )
    db.expire_all()
    return section_results(db, section)
