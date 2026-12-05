"""Mark sheets and marks entry (FR-EXM-2…4, ARCHITECTURE.md §4.3). Services never commit.

A sheet is one exam, one section, one subject; the sheets of a section are created the first
time they are listed, one per subject of the grade's curriculum. The students on a sheet are
the section's active enrollments.

Rules:
- a teacher (`marks:enter` without `marks:lock`) reaches only the sheets of subjects they teach
  in the section (403 `out_of_scope`) and changes marks only while the sheet is a draft (409
  `sheet_submitted`); `marks:lock` holders reach every sheet and may also edit submitted ones;
- marks change only while the exam is open (409 `exam_not_open`), never on a locked sheet (409
  `sheet_locked`) nor in a closed year (409 `year_closed`);
- each entry: 0…`max_marks` (422 `out_of_range`), not both a mark and absent (422
  `absent_with_marks`), an active student of the section (422 `not_in_section`), once (422
  `duplicate`); nothing is saved if any entry is refused;
- draft → submitted needs every active student marked or absent (422 `marks`/`missing`, with
  `details.missing`); submitted → locked (`marks:lock`, optional reason); locked → draft
  (`marks:lock`, reason required) so the teacher can correct it; any other move is 409
  `invalid_transition`. Every change is audited; lock and unlock with their reason.
"""

from collections.abc import Sequence
from typing import Any

from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core import audit, clock
from app.core.audit import AuditAction
from app.core.errors import Conflict, NotFound, ValidationFailed
from app.core.permissions import Permission, permissions_for
from app.core.scope import is_scoped, out_of_scope, teacher_sheet_pairs
from app.modules.academics.service import ensure_year_open
from app.modules.classes.models import Section
from app.modules.enrollments.models import Enrollment, EnrollmentStatus
from app.modules.exams.models import Exam, ExamKind, ExamStatus
from app.modules.marks.models import Mark, MarkSheet, SheetStatus
from app.modules.marks.schemas import MarkIn, MarkRow, SectionSheets, SheetRead, SheetSummary
from app.modules.results.engine import Outcome
from app.modules.results.models import AnnualResult, AnnualResultSubject
from app.modules.results.service import ensure_not_finalized, is_finalized
from app.modules.students.models import Student
from app.modules.students.service import student_name
from app.modules.subjects.models import GradeSubject
from app.modules.users.models import User


def _scoped(user: User) -> bool:
    return is_scoped(user, Permission.MARKS_LOCK)


def _can_lock(user: User) -> bool:
    return Permission.MARKS_LOCK in permissions_for(user)


def _active(section_id: int) -> Select[Enrollment]:
    return (
        select(Enrollment)
        .join(Enrollment.student)
        .where(Enrollment.section_id == section_id, Enrollment.status == EnrollmentStatus.ACTIVE)
        .options(selectinload(Enrollment.student))
        .order_by(
            Enrollment.roll_no.asc().nulls_last(),
            Student.first_name,
            Student.father_name,
            Enrollment.id,
        )
    )


def _retaking(section_id: int, subject_id: int) -> Select[int]:
    """Enrollments with a conditional result that failed `subject_id` (P6-06)."""
    return (
        select(AnnualResult.enrollment_id)
        .join(AnnualResult.subjects)
        .where(
            AnnualResult.section_id == section_id,
            AnnualResult.outcome == Outcome.CONDITIONAL,
            AnnualResultSubject.subject_id == subject_id,
            AnnualResultSubject.passed.is_(False),
        )
    )


def roll(exam: Exam, section_id: int, subject_id: int) -> Select[Enrollment]:
    """Who is on a sheet: the section's active students, or for a retake only the conditional
    students who failed the subject."""
    stmt = _active(section_id)
    if exam.kind == ExamKind.RETAKE:
        stmt = stmt.where(Enrollment.id.in_(_retaking(section_id, subject_id)))
    return stmt


def _where(sheet: MarkSheet) -> str:
    return (
        f"{sheet.subject.code} of {sheet.section.grade_level.name} {sheet.section.name} "
        f"({sheet.exam.name})"
    )


# --- the sheets of a section ------------------------------------------------------------------


def section_sheets(db: Session, *, actor: User, exam: Exam, section: Section) -> SectionSheets:
    """One sheet per curriculum subject (a teacher's own subjects only), created on first use,
    with how many students on it have been marked. A retake exam offers only the subjects a
    conditional student failed, once the results are final (409 `results_not_final`)."""
    if section.academic_year_id != exam.academic_year_id:
        raise ValidationFailed([{"field": "section_id", "code": "other_year"}])
    retake = exam.kind == ExamKind.RETAKE
    if retake and not is_finalized(db, section.id):
        raise Conflict(
            "Retake sheets are made from the section's final results; finalise them first.",
            code="results_not_final",
        )
    curriculum = list(
        db.scalars(
            select(GradeSubject)
            .where(GradeSubject.grade_level_id == section.grade_level_id)
            .options(selectinload(GradeSubject.subject))
            .order_by(GradeSubject.sort_order, GradeSubject.id)
        )
    )
    if _scoped(actor):
        mine = {
            subject
            for sec, subject in teacher_sheet_pairs(db, actor, section.academic_year_id)
            if sec == section.id
        }
        if not mine:
            raise out_of_scope()
        curriculum = [c for c in curriculum if c.subject_id in mine]
    retakers: dict[int, int] = {}
    if retake:
        # Only subjects that a conditional student failed, with how many failed each.
        retakers = {
            subject_id: count
            for subject_id, count in db.execute(
                select(AnnualResultSubject.subject_id, func.count())
                .join(AnnualResultSubject.result)
                .join(AnnualResult.enrollment)
                .where(
                    AnnualResult.section_id == section.id,
                    AnnualResult.outcome == Outcome.CONDITIONAL,
                    AnnualResultSubject.passed.is_(False),
                    Enrollment.status == EnrollmentStatus.ACTIVE,
                )
                .group_by(AnnualResultSubject.subject_id)
            )
        }
        curriculum = [c for c in curriculum if c.subject_id in retakers]

    sheets = {
        s.subject_id: s
        for s in db.scalars(
            select(MarkSheet).where(
                MarkSheet.exam_id == exam.id, MarkSheet.section_id == section.id
            )
        )
    }
    created = []
    for item in curriculum:
        if item.subject_id not in sheets:
            sheet = MarkSheet(
                exam_id=exam.id,
                section_id=section.id,
                subject_id=item.subject_id,
                status=SheetStatus.DRAFT,
            )
            db.add(sheet)
            sheets[item.subject_id] = sheet
            created.append(item.subject.code)
    if created:
        db.flush()
        audit.record(
            db,
            actor,
            AuditAction.CREATE,
            "mark_sheet",
            None,
            f"Created mark sheets for {section.grade_level.name} {section.name} ({exam.name}): "
            + ", ".join(created),
        )

    total = db.scalar(
        select(func.count())
        .select_from(Enrollment)
        .where(Enrollment.section_id == section.id, Enrollment.status == EnrollmentStatus.ACTIVE)
    )
    ids = [s.id for s in sheets.values()]
    entered: dict[int, int] = {
        sheet_id: count
        for sheet_id, count in db.execute(
            select(Mark.mark_sheet_id, func.count())
            .join(Mark.enrollment)
            .where(
                Mark.mark_sheet_id.in_(ids),
                Enrollment.section_id == section.id,
                Enrollment.status == EnrollmentStatus.ACTIVE,
                or_(Mark.marks_obtained.is_not(None), Mark.is_absent.is_(True)),
            )
            .group_by(Mark.mark_sheet_id)
        )
    }
    return SectionSheets(
        exam_id=exam.id,
        section_id=section.id,
        sheets=[
            SheetSummary(
                id=sheets[c.subject_id].id,
                subject_id=c.subject_id,
                subject_code=c.subject.code,
                subject_name=c.subject.name,
                status=sheets[c.subject_id].status,
                entered=entered.get(sheets[c.subject_id].id, 0),
                total=retakers.get(c.subject_id, 0) if retake else total or 0,
            )
            for c in curriculum
        ],
    )


# --- one sheet --------------------------------------------------------------------------------


def get_sheet(db: Session, sheet_id: int) -> MarkSheet:
    sheet = db.scalars(
        select(MarkSheet)
        .where(MarkSheet.id == sheet_id)
        .options(
            selectinload(MarkSheet.exam).selectinload(Exam.academic_year),
            selectinload(MarkSheet.section).selectinload(Section.grade_level),
            selectinload(MarkSheet.subject),
            selectinload(MarkSheet.submitter),
            selectinload(MarkSheet.locker),
        )
    ).one_or_none()
    if sheet is None:
        raise NotFound("Mark sheet not found.")
    return sheet


def ensure_in_scope(db: Session, user: User, sheet: MarkSheet) -> None:
    """403 `out_of_scope` for a teacher who does not teach this subject in this section."""
    if _scoped(user):
        pairs = teacher_sheet_pairs(db, user, sheet.exam.academic_year_id)
        if (sheet.section_id, sheet.subject_id) not in pairs:
            raise out_of_scope()


def sheet_read(db: Session, sheet: MarkSheet) -> SheetRead:
    marks = {
        m.enrollment_id: m for m in db.scalars(select(Mark).where(Mark.mark_sheet_id == sheet.id))
    }
    active = list(db.scalars(roll(sheet.exam, sheet.section_id, sheet.subject_id)))
    active_ids = {e.id for e in active}
    # Students who have left keep their marks; they are listed after the class.
    gone = list(
        db.scalars(
            select(Enrollment)
            .where(Enrollment.id.in_([i for i in marks if i not in active_ids]))
            .options(selectinload(Enrollment.student))
            .order_by(Enrollment.id)
        )
    )

    def row(e: Enrollment, is_active: bool) -> MarkRow:
        mark = marks.get(e.id)
        return MarkRow(
            enrollment_id=e.id,
            student_id=e.student_id,
            roll_no=e.roll_no,
            admission_no=e.student.admission_no,
            first_name=e.student.first_name,
            last_name=e.student.last_name,
            father_name=e.student.father_name,
            gender=e.student.gender,
            active=is_active,
            marks_obtained=mark.marks_obtained if mark else None,
            is_absent=mark.is_absent if mark else False,
        )

    return SheetRead(
        id=sheet.id,
        exam_id=sheet.exam_id,
        exam_name=sheet.exam.name,
        exam_kind=sheet.exam.kind,
        exam_status=sheet.exam.status,
        max_marks=sheet.exam.max_marks,
        section_id=sheet.section_id,
        section_name=sheet.section.name,
        grade_level_name=sheet.section.grade_level.name,
        subject_id=sheet.subject_id,
        subject_code=sheet.subject.code,
        subject_name=sheet.subject.name,
        status=sheet.status,
        submitted_by=sheet.submitter.full_name if sheet.submitter else None,
        submitted_at=sheet.submitted_at,
        locked_by=sheet.locker.full_name if sheet.locker else None,
        locked_at=sheet.locked_at,
        rows=[row(e, True) for e in active] + [row(e, False) for e in gone],
    )


def save_marks(db: Session, *, actor: User, sheet: MarkSheet, items: Sequence[MarkIn]) -> MarkSheet:
    """Create or change the listed students' marks; students not listed keep theirs."""
    ensure_in_scope(db, actor, sheet)
    ensure_year_open(sheet.exam.academic_year)
    if sheet.exam.status != ExamStatus.OPEN:
        raise Conflict("Marks can be entered only while the exam is open.", code="exam_not_open")
    if sheet.status == SheetStatus.LOCKED:
        raise Conflict("This mark sheet is locked.", code="sheet_locked")
    if sheet.status == SheetStatus.SUBMITTED and not _can_lock(actor):
        raise Conflict("This mark sheet has been submitted.", code="sheet_submitted")

    active = {e.id for e in db.scalars(roll(sheet.exam, sheet.section_id, sheet.subject_id))}
    outsider = "not_retaking" if sheet.exam.kind == ExamKind.RETAKE else "not_in_section"
    maximum = sheet.exam.max_marks
    errors: list[dict[str, str]] = []
    seen: set[int] = set()
    for index, item in enumerate(items):
        if item.enrollment_id in seen:
            errors.append({"field": f"{index}.enrollment_id", "code": "duplicate"})
        elif item.enrollment_id not in active:
            errors.append({"field": f"{index}.enrollment_id", "code": outsider})
        seen.add(item.enrollment_id)
        if item.marks_obtained is not None:
            if item.is_absent:
                errors.append({"field": f"{index}.is_absent", "code": "absent_with_marks"})
            if not 0 <= item.marks_obtained <= maximum:
                errors.append({"field": f"{index}.marks_obtained", "code": "out_of_range"})
    if errors:
        failure = ValidationFailed(errors)
        failure.details["max_marks"] = maximum
        raise failure

    existing = {
        m.enrollment_id: m for m in db.scalars(select(Mark).where(Mark.mark_sheet_id == sheet.id))
    }
    changed = 0
    for item in items:
        mark = existing.get(item.enrollment_id)
        if mark is None:
            if item.marks_obtained is None and not item.is_absent:
                continue  # nothing to clear
            db.add(
                Mark(
                    mark_sheet_id=sheet.id,
                    enrollment_id=item.enrollment_id,
                    marks_obtained=item.marks_obtained,
                    is_absent=item.is_absent,
                    entered_by=actor.id,
                )
            )
            changed += 1
        elif (mark.marks_obtained, mark.is_absent) != (item.marks_obtained, item.is_absent):
            mark.marks_obtained, mark.is_absent = item.marks_obtained, item.is_absent
            mark.entered_by = actor.id
            changed += 1
    db.flush()
    if changed:
        audit.record(
            db,
            actor,
            AuditAction.UPDATE,
            "mark_sheet",
            sheet.id,
            f"Entered marks on {_where(sheet)}: {changed} changed",
            {"marks_changed": [None, changed]},
        )
    return sheet


# --- status -----------------------------------------------------------------------------------


def _invalid(sheet: MarkSheet, to: SheetStatus) -> Conflict:
    return Conflict(
        f"A {sheet.status.value} mark sheet cannot become {to.value}.",
        code="invalid_transition",
        details={"from": sheet.status.value, "to": to.value},
    )


def _record(
    db: Session,
    actor: User,
    sheet: MarkSheet,
    action: AuditAction,
    verb: str,
    before: SheetStatus,
    reason: str | None = None,
) -> None:
    db.expire(sheet, ["submitter", "locker"])  # the ids changed: load the users afresh
    changes: dict[str, Any] = {"status": [before.value, sheet.status.value]}
    if reason:
        changes["reason"] = [None, reason]
    audit.record(
        db,
        actor,
        action,
        "mark_sheet",
        sheet.id,
        f"{verb} the mark sheet {_where(sheet)}" + (f": {reason}" if reason else ""),
        changes,
    )


def submit(db: Session, *, actor: User, sheet: MarkSheet) -> MarkSheet:
    """draft → submitted, once every active student has a mark or is absent."""
    ensure_in_scope(db, actor, sheet)
    ensure_year_open(sheet.exam.academic_year)
    if sheet.status != SheetStatus.DRAFT:
        raise _invalid(sheet, SheetStatus.SUBMITTED)
    done = {
        m.enrollment_id
        for m in db.scalars(select(Mark).where(Mark.mark_sheet_id == sheet.id))
        if m.marks_obtained is not None or m.is_absent
    }
    missing = [
        e
        for e in db.scalars(roll(sheet.exam, sheet.section_id, sheet.subject_id))
        if e.id not in done
    ]
    if missing:
        failure = ValidationFailed([{"field": "marks", "code": "missing"}])
        failure.details["missing"] = [
            {
                "enrollment_id": e.id,
                "student_id": e.student_id,
                "name": student_name(e.student),
                "roll_no": e.roll_no,
            }
            for e in missing
        ]
        raise failure
    sheet.status = SheetStatus.SUBMITTED
    sheet.submitted_by, sheet.submitted_at = actor.id, clock.now_utc()
    db.flush()
    _record(db, actor, sheet, AuditAction.UPDATE, "Submitted", SheetStatus.DRAFT)
    return sheet


def lock(db: Session, *, actor: User, sheet: MarkSheet, reason: str | None) -> MarkSheet:
    """submitted → locked."""
    ensure_year_open(sheet.exam.academic_year)
    if sheet.status != SheetStatus.SUBMITTED:
        raise _invalid(sheet, SheetStatus.LOCKED)
    sheet.status = SheetStatus.LOCKED
    sheet.locked_by, sheet.locked_at = actor.id, clock.now_utc()
    db.flush()
    _record(db, actor, sheet, AuditAction.LOCK, "Locked", SheetStatus.SUBMITTED, reason)
    return sheet


def unlock(db: Session, *, actor: User, sheet: MarkSheet, reason: str) -> MarkSheet:
    """locked → draft, so the teacher can correct it. Not while the section's results are
    final (409 `results_finalized`)."""
    ensure_year_open(sheet.exam.academic_year)
    if sheet.exam.kind != ExamKind.RETAKE:  # retakes happen after the results are final
        ensure_not_finalized(db, sheet.section_id)
    if sheet.status != SheetStatus.LOCKED:
        raise _invalid(sheet, SheetStatus.DRAFT)
    sheet.status = SheetStatus.DRAFT
    sheet.locked_by, sheet.locked_at = None, None
    sheet.submitted_by, sheet.submitted_at = None, None
    db.flush()
    _record(db, actor, sheet, AuditAction.UNLOCK, "Unlocked", SheetStatus.LOCKED, reason)
    return sheet
