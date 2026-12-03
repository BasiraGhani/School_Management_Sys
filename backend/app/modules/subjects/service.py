"""Subjects and the curriculum of each grade (FR-ACA-6, FR-ACA-7). Services never commit.

Rules:
- subject codes are unique regardless of case (they are stored in upper case);
- a subject that is in use cannot be deleted (409 `has_dependents`); it is deactivated
  instead, and an inactive subject cannot be added to a curriculum;
- `replace_curriculum` checks the whole list before changing anything: a subject may appear
  once, and must exist and be active.
"""

from typing import Any

from sqlalchemy import Select, or_, select
from sqlalchemy.orm import QueryableAttribute, Session, contains_eager

from app.core import audit
from app.core.audit import AuditAction
from app.core.db import delete_or_conflict
from app.core.errors import Conflict, NotFound, ValidationFailed
from app.core.pagination import Page, PageParams, paginate, sort_order
from app.core.text import LIKE_ESCAPE, contains_pattern
from app.modules.classes.models import GradeLevel
from app.modules.subjects.models import GradeSubject, Subject
from app.modules.subjects.schemas import (
    CurriculumItem,
    CurriculumItemRead,
    SubjectCreate,
    SubjectRead,
    SubjectUpdate,
)
from app.modules.users.models import User

SUBJECT_FIELDS = ("name", "code", "is_active")
SUBJECT_SORT: dict[str, QueryableAttribute[Any]] = {"name": Subject.name, "code": Subject.code}


# --- subjects ---------------------------------------------------------------------------------


def get_subject(db: Session, subject_id: int) -> Subject:
    subject = db.get(Subject, subject_id)
    if subject is None:
        raise NotFound("Subject not found.")
    return subject


def list_subjects(
    db: Session,
    params: PageParams,
    *,
    q: str | None = None,
    is_active: bool | None = None,
    sort: str | None = None,
) -> Page[SubjectRead]:
    stmt = select(Subject)
    if q:
        pattern = contains_pattern(q.strip())
        stmt = stmt.where(
            or_(
                Subject.name.ilike(pattern, escape=LIKE_ESCAPE),
                Subject.code.ilike(pattern, escape=LIKE_ESCAPE),
            )
        )
    if is_active is not None:
        stmt = stmt.where(Subject.is_active.is_(is_active))
    stmt = stmt.order_by(*sort_order(sort, SUBJECT_SORT, default="name"), Subject.id)
    return paginate(db, stmt, params).map(SubjectRead.model_validate)


def _check_code(db: Session, code: str, exclude: Subject | None) -> None:
    clash = db.scalars(select(Subject).where(Subject.code == code)).first()
    if clash is not None and clash is not exclude:
        raise Conflict(
            "A subject with this code exists.", code="duplicate", details={"field": "code"}
        )


def create_subject(db: Session, *, actor: User, data: SubjectCreate) -> Subject:
    _check_code(db, data.code, None)
    subject = Subject(name=data.name, code=data.code)
    db.add(subject)
    db.flush()
    audit.record(
        db,
        actor,
        AuditAction.CREATE,
        "subject",
        subject.id,
        f"Created subject '{subject.code}'",
        audit.diff({}, audit.snapshot(subject, SUBJECT_FIELDS)),
    )
    return subject


def update_subject(
    db: Session, *, actor: User, subject: Subject, changes: SubjectUpdate
) -> Subject:
    data = changes.model_dump(exclude_unset=True)
    missing = [{"field": f, "code": "required"} for f, v in data.items() if v is None]
    if missing:
        raise ValidationFailed(missing)
    if "code" in data:
        _check_code(db, data["code"], subject)
    before = audit.snapshot(subject, SUBJECT_FIELDS)
    for field, value in data.items():
        setattr(subject, field, value)
    db.flush()
    changed = audit.diff(before, audit.snapshot(subject, SUBJECT_FIELDS))
    if changed:
        audit.record(
            db,
            actor,
            AuditAction.UPDATE,
            "subject",
            subject.id,
            f"Updated subject '{subject.code}'",
            changed,
        )
    return subject


def set_subject_active(db: Session, *, actor: User, subject: Subject, active: bool) -> Subject:
    """Activate or deactivate. Curricula keep a deactivated subject until they are replaced."""
    if subject.is_active == active:
        return subject
    subject.is_active = active
    db.flush()
    audit.record(
        db,
        actor,
        AuditAction.UPDATE,
        "subject",
        subject.id,
        f"{'Activated' if active else 'Deactivated'} subject '{subject.code}'",
        {"is_active": [not active, active]},
    )
    return subject


def delete_subject(db: Session, *, actor: User, subject: Subject) -> None:
    """Only a subject that nothing refers to; otherwise 409 `has_dependents` (deactivate it)."""
    subject_id, code = subject.id, subject.code
    delete_or_conflict(db, subject, "subject")
    audit.record(db, actor, AuditAction.DELETE, "subject", subject_id, f"Deleted subject '{code}'")


# --- curriculum -------------------------------------------------------------------------------


def _curriculum(grade: GradeLevel) -> Select[GradeSubject]:
    return (
        select(GradeSubject)
        .join(GradeSubject.subject)
        .options(contains_eager(GradeSubject.subject))
        .where(GradeSubject.grade_level_id == grade.id)
        .order_by(GradeSubject.sort_order, Subject.code, GradeSubject.id)
    )


def curriculum_item(row: GradeSubject) -> CurriculumItemRead:
    return CurriculumItemRead(
        subject_id=row.subject_id,
        subject_code=row.subject.code,
        subject_name=row.subject.name,
        subject_is_active=row.subject.is_active,
        sort_order=row.sort_order,
        counts_in_total=row.counts_in_total,
    )


def list_curriculum(db: Session, grade: GradeLevel, params: PageParams) -> Page[CurriculumItemRead]:
    """The grade's subjects in `sort_order`."""
    return paginate(db, _curriculum(grade), params).map(curriculum_item)


def get_curriculum(db: Session, grade: GradeLevel) -> list[CurriculumItemRead]:
    return [curriculum_item(row) for row in db.scalars(_curriculum(grade))]


def _summary(items: list[CurriculumItemRead]) -> list[dict[str, Any]]:
    return [
        {"code": i.subject_code, "sort_order": i.sort_order, "counts_in_total": i.counts_in_total}
        for i in items
    ]


def replace_curriculum(
    db: Session, *, actor: User, grade: GradeLevel, items: list[CurriculumItem]
) -> list[CurriculumItemRead]:
    """Make `items` the grade's whole curriculum. Nothing changes unless every item is valid.

    Rows are matched by subject, so a subject that stays keeps its row.
    """
    ids = [item.subject_id for item in items]
    found = {s.id: s for s in db.scalars(select(Subject).where(Subject.id.in_(ids)))}
    errors = []
    seen: set[int] = set()
    for index, item in enumerate(items):
        field = f"{index}.subject_id"
        if item.subject_id in seen:
            errors.append({"field": field, "code": "duplicate"})
        elif item.subject_id not in found:
            errors.append({"field": field, "code": "not_found"})
        elif not found[item.subject_id].is_active:
            errors.append({"field": field, "code": "inactive"})
        seen.add(item.subject_id)
    if errors:
        raise ValidationFailed(errors)

    before = get_curriculum(db, grade)
    rows = {
        row.subject_id: row
        for row in db.scalars(select(GradeSubject).where(GradeSubject.grade_level_id == grade.id))
    }
    for item in items:
        row = rows.pop(item.subject_id, None)
        if row is None:
            db.add(GradeSubject(grade_level_id=grade.id, **item.model_dump()))
        else:
            row.sort_order, row.counts_in_total = item.sort_order, item.counts_in_total
    for row in rows.values():
        db.delete(row)
    db.flush()

    after = get_curriculum(db, grade)
    if _summary(before) != _summary(after):
        audit.record(
            db,
            actor,
            AuditAction.UPDATE,
            "grade_level",
            grade.id,
            f"Updated the subjects of '{grade.name}'",
            {"subjects": [_summary(before), _summary(after)]},
        )
    return after
