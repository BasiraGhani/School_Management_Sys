"""Exams (FR-EXM-1, D-009). Services never commit.

Rules:
- one exam per kind per academic year (409 `duplicate`, `details.field = "kind"`);
- `max_marks` defaults from the assessment settings: `midterm_max`, `final_max`, or both added
  for a retake; it cannot change once any mark has been entered for the exam (409
  `marks_exist`);
- a term must belong to the exam's year (422 `other_year`), dates must lie inside it (422
  `outside_year`) and end on or after the start (422 `end_before_start`);
- nothing changes in a closed year (409 `year_closed`);
- the status moves draft → open → closed (409 `invalid_transition` otherwise); reopening a
  closed exam needs the admin role (403 `forbidden`) and a reason, and is audited.
"""

import datetime as dt

from sqlalchemy import Select, case, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core import audit
from app.core.audit import AuditAction
from app.core.db import delete_or_conflict
from app.core.errors import Conflict, Forbidden, NotFound, ValidationFailed
from app.core.pagination import Page, PageParams, paginate
from app.core.permissions import Role
from app.modules.academics.models import AcademicYear, Term
from app.modules.academics.service import ensure_year_open
from app.modules.exams.models import Exam, ExamKind, ExamStatus
from app.modules.exams.schemas import ExamCreate, ExamRead, ExamUpdate
from app.modules.marks.models import Mark, MarkSheet
from app.modules.settings.service import get_school_settings
from app.modules.users.models import User

FIELDS = ("name", "term_id", "max_marks", "start_date", "end_date", "status")
_KIND_ORDER = case(
    {ExamKind.MIDTERM: 0, ExamKind.FINAL: 1, ExamKind.RETAKE: 2}, value=Exam.kind, else_=3
)


def exam_read(exam: Exam) -> ExamRead:
    return ExamRead(
        id=exam.id,
        academic_year_id=exam.academic_year_id,
        academic_year_name=exam.academic_year.name,
        term_id=exam.term_id,
        term_name=exam.term.name if exam.term else None,
        name=exam.name,
        kind=exam.kind,
        max_marks=exam.max_marks,
        start_date=exam.start_date,
        end_date=exam.end_date,
        status=exam.status,
        created_at=exam.created_at,
        updated_at=exam.updated_at,
    )


def _exams() -> Select[Exam]:
    return select(Exam).options(selectinload(Exam.academic_year), selectinload(Exam.term))


def get_exam(db: Session, exam_id: int) -> Exam:
    exam = db.scalars(_exams().where(Exam.id == exam_id)).one_or_none()
    if exam is None:
        raise NotFound("Exam not found.")
    return exam


def list_exams(db: Session, params: PageParams, *, year_id: int | None) -> Page[ExamRead]:
    """By year (newest first), then midterm, final, retake."""
    stmt = _exams().join(Exam.academic_year)
    if year_id is not None:
        stmt = stmt.where(Exam.academic_year_id == year_id)
    stmt = stmt.order_by(AcademicYear.start_date.desc(), _KIND_ORDER, Exam.id)
    return paginate(db, stmt, params).map(exam_read)


def default_max_marks(db: Session, kind: ExamKind) -> int:
    assessment = get_school_settings(db).assessment
    if kind == ExamKind.MIDTERM:
        return assessment.midterm_max
    if kind == ExamKind.FINAL:
        return assessment.final_max
    return assessment.midterm_max + assessment.final_max


def has_marks(db: Session, exam: Exam) -> bool:
    """Whether any mark (or absence) has been entered for the exam."""
    first = db.scalars(
        select(Mark.id)
        .join(Mark.sheet)
        .where(
            MarkSheet.exam_id == exam.id,
            or_(Mark.marks_obtained.is_not(None), Mark.is_absent.is_(True)),
        )
        .limit(1)
    ).first()
    return first is not None


def _check(
    db: Session,
    year: AcademicYear,
    *,
    term_id: int | None,
    start: dt.date | None,
    end: dt.date | None,
) -> None:
    errors: list[dict[str, str]] = []
    if term_id is not None:
        term = db.get(Term, term_id)
        if term is None:
            errors.append({"field": "term_id", "code": "not_found"})
        elif term.academic_year_id != year.id:
            errors.append({"field": "term_id", "code": "other_year"})
    for field, day in (("start_date", start), ("end_date", end)):
        if day is not None and not year.start_date <= day <= year.end_date:
            errors.append({"field": field, "code": "outside_year"})
    if start is not None and end is not None and end < start:
        errors.append({"field": "end_date", "code": "end_before_start"})
    if errors:
        raise ValidationFailed(errors)


def _duplicate() -> Conflict:
    return Conflict(
        "This year already has an exam of this kind.", code="duplicate", details={"field": "kind"}
    )


def create_exam(db: Session, *, actor: User, data: ExamCreate) -> Exam:
    year = db.get(AcademicYear, data.academic_year_id)
    if year is None:
        raise ValidationFailed([{"field": "academic_year_id", "code": "not_found"}])
    ensure_year_open(year)
    _check(db, year, term_id=data.term_id, start=data.start_date, end=data.end_date)
    taken = db.scalars(
        select(Exam.id).where(Exam.academic_year_id == year.id, Exam.kind == data.kind)
    ).first()
    if taken is not None:
        raise _duplicate()
    exam = Exam(
        academic_year_id=year.id,
        term_id=data.term_id,
        name=data.name,
        kind=data.kind,
        max_marks=data.max_marks or default_max_marks(db, data.kind),
        start_date=data.start_date,
        end_date=data.end_date,
        status=ExamStatus.DRAFT,
    )
    db.add(exam)
    db.flush()
    audit.record(
        db,
        actor,
        AuditAction.CREATE,
        "exam",
        exam.id,
        f"Created the {exam.kind.value} exam '{exam.name}' of {year.name}",
        audit.diff({}, audit.snapshot(exam, FIELDS)),
    )
    return get_exam(db, exam.id)


def update_exam(db: Session, *, actor: User, exam: Exam, changes: ExamUpdate) -> Exam:
    ensure_year_open(exam.academic_year)
    values = changes.model_dump(exclude_unset=True)
    for required in ("name", "max_marks"):
        if required in values and values[required] is None:
            raise ValidationFailed([{"field": required, "code": "required"}])
    _check(
        db,
        exam.academic_year,
        term_id=values.get("term_id", exam.term_id),
        start=values.get("start_date", exam.start_date),
        end=values.get("end_date", exam.end_date),
    )
    if values.get("max_marks", exam.max_marks) != exam.max_marks and has_marks(db, exam):
        raise Conflict(
            "Marks have been entered for this exam; its maximum cannot change.",
            code="marks_exist",
        )
    before = audit.snapshot(exam, FIELDS)
    for field, value in values.items():
        setattr(exam, field, value)
    db.flush()
    changed = audit.diff(before, audit.snapshot(exam, FIELDS))
    if changed:
        audit.record(
            db, actor, AuditAction.UPDATE, "exam", exam.id, f"Updated exam '{exam.name}'", changed
        )
    db.expire(exam)
    return get_exam(db, exam.id)


def delete_exam(db: Session, *, actor: User, exam: Exam) -> None:
    ensure_year_open(exam.academic_year)
    summary = f"Deleted the {exam.kind.value} exam '{exam.name}' of {exam.academic_year.name}"
    exam_id, snapshot = exam.id, audit.snapshot(exam, FIELDS)
    delete_or_conflict(db, exam, "exam")
    audit.record(db, actor, AuditAction.DELETE, "exam", exam_id, summary, audit.diff(snapshot, {}))


def _invalid(exam: Exam, to: ExamStatus) -> Conflict:
    return Conflict(
        f"An exam that is {exam.status.value} cannot become {to.value}.",
        code="invalid_transition",
        details={"from": exam.status.value, "to": to.value},
    )


_NEXT = {ExamStatus.DRAFT: ExamStatus.OPEN, ExamStatus.OPEN: ExamStatus.CLOSED}


def _move(
    db: Session,
    *,
    actor: User,
    exam: Exam,
    to: ExamStatus,
    action: AuditAction,
    verb: str,
    reason: str | None = None,
) -> Exam:
    ensure_year_open(exam.academic_year)
    allowed = _NEXT.get(exam.status) == to or (
        exam.status == ExamStatus.CLOSED and to == ExamStatus.OPEN
    )
    if not allowed:
        raise _invalid(exam, to)
    before = exam.status
    exam.status = to
    db.flush()
    audit.record(
        db,
        actor,
        action,
        "exam",
        exam.id,
        f"{verb} exam '{exam.name}'" + (f": {reason}" if reason else ""),
        {"status": [before.value, to.value]},
    )
    return exam


def open_exam(db: Session, *, actor: User, exam: Exam) -> Exam:
    """draft → open: marks can be entered."""
    if exam.status != ExamStatus.DRAFT:
        raise _invalid(exam, ExamStatus.OPEN)
    return _move(
        db, actor=actor, exam=exam, to=ExamStatus.OPEN, action=AuditAction.UPDATE, verb="Opened"
    )


def close_exam(db: Session, *, actor: User, exam: Exam) -> Exam:
    """open → closed: no more marks."""
    return _move(
        db, actor=actor, exam=exam, to=ExamStatus.CLOSED, action=AuditAction.LOCK, verb="Closed"
    )


def reopen_exam(db: Session, *, actor: User, exam: Exam, reason: str) -> Exam:
    """closed → open, by an admin, with a reason."""
    if Role.ADMIN not in actor.roles:
        raise Forbidden("Only an admin can reopen a closed exam.", code="forbidden")
    if exam.status != ExamStatus.CLOSED:
        raise _invalid(exam, ExamStatus.OPEN)
    return _move(
        db,
        actor=actor,
        exam=exam,
        to=ExamStatus.OPEN,
        action=AuditAction.UNLOCK,
        verb="Reopened",
        reason=reason,
    )
