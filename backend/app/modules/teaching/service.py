"""Class teachers and teaching assignments (FR-TCH-1, FR-TCH-2). Services never commit.

Rules:
- the class teacher and every assigned teacher must be an active staff member of type
  teacher (422 `not_a_teacher` / `not_active` on the field);
- an assigned subject must be in the curriculum of the section's grade (422
  `not_in_curriculum`); a subject appears once per section (422 `duplicate`);
- nothing changes in a closed year (409 `year_closed`);
- `replace_assignments` checks the whole list before changing anything; a subject's timetable
  entries move to its new teacher, or the change is refused (409 `timetable_conflict`,
  `in_timetable`).
"""

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core import audit
from app.core.audit import AuditAction
from app.core.errors import ValidationFailed
from app.core.pagination import Page, PageParams, paginate
from app.core.scope import scope_year, staff_id_of
from app.modules.academics.service import ensure_year_open
from app.modules.classes.models import Section
from app.modules.staff.models import Staff, StaffStatus, StaffType
from app.modules.staff.service import staff_name
from app.modules.subjects.models import GradeSubject, Subject
from app.modules.teaching.models import TeachingAssignment
from app.modules.teaching.schemas import (
    AssignmentItem,
    AssignmentRead,
    MyTeaching,
    TaughtSection,
    TaughtSubject,
)
from app.modules.timetable.service import apply_assignment_changes
from app.modules.users.models import User


def _teacher_problem(staff: Staff | None) -> str | None:
    if staff is None:
        return "not_found"
    if staff.staff_type != StaffType.TEACHER:
        return "not_a_teacher"
    if staff.status != StaffStatus.ACTIVE:
        return "not_active"
    return None


def set_class_teacher(
    db: Session, *, actor: User, section: Section, staff_id: int | None
) -> Section:
    """Make `staff_id` the class teacher (or remove the class teacher with None)."""
    ensure_year_open(section.academic_year)
    staff = db.get(Staff, staff_id) if staff_id is not None else None
    if staff_id is not None:
        problem = _teacher_problem(staff)
        if problem:
            raise ValidationFailed([{"field": "staff_id", "code": problem}])
    before = staff_name(section.class_teacher) if section.class_teacher else None
    after = staff_name(staff) if staff else None
    if section.class_teacher_id != staff_id:
        section.class_teacher_id = staff_id
        db.flush()
        audit.record(
            db,
            actor,
            AuditAction.UPDATE,
            "section",
            section.id,
            f"Set the class teacher of {section.grade_level.name} {section.name} "
            f"to {after or 'nobody'}",
            {"class_teacher": [before, after]},
        )
        db.expire(section, ["class_teacher"])
    return section


def _assignments(section: Section) -> Any:
    return (
        select(TeachingAssignment)
        .join(TeachingAssignment.subject)
        .where(TeachingAssignment.section_id == section.id)
        .options(selectinload(TeachingAssignment.subject), selectinload(TeachingAssignment.staff))
        .order_by(Subject.code, TeachingAssignment.id)
    )


def _read(a: TeachingAssignment) -> AssignmentRead:
    return AssignmentRead(
        subject_id=a.subject_id,
        subject_code=a.subject.code,
        subject_name=a.subject.name,
        staff_id=a.staff_id,
        staff_name=staff_name(a.staff),
    )


def list_assignments(db: Session, section: Section, params: PageParams) -> Page[AssignmentRead]:
    """By subject code."""
    return paginate(db, _assignments(section), params).map(_read)


def replace_assignments(
    db: Session, *, actor: User, section: Section, items: list[AssignmentItem]
) -> list[AssignmentRead]:
    """Make `items` the section's whole set of assignments; nothing changes if any is invalid."""
    ensure_year_open(section.academic_year)
    curriculum = set(
        db.scalars(
            select(GradeSubject.subject_id).where(
                GradeSubject.grade_level_id == section.grade_level_id
            )
        )
    )
    staff = {
        s.id: s for s in db.scalars(select(Staff).where(Staff.id.in_([i.staff_id for i in items])))
    }
    errors: list[dict[str, Any]] = []
    seen: set[int] = set()
    for index, item in enumerate(items):
        if item.subject_id in seen:
            errors.append({"field": f"{index}.subject_id", "code": "duplicate"})
        elif item.subject_id not in curriculum:
            errors.append({"field": f"{index}.subject_id", "code": "not_in_curriculum"})
        seen.add(item.subject_id)
        problem = _teacher_problem(staff.get(item.staff_id))
        if problem:
            errors.append({"field": f"{index}.staff_id", "code": problem})
    if errors:
        raise ValidationFailed(errors)
    # The timetable follows: a subject's lessons move to its new teacher, or nothing changes.
    apply_assignment_changes(
        db, section=section, new_teachers={i.subject_id: i.staff_id for i in items}
    )

    before = [_summary(a) for a in db.scalars(_assignments(section))]
    rows = {
        a.subject_id: a
        for a in db.scalars(
            select(TeachingAssignment).where(TeachingAssignment.section_id == section.id)
        )
    }
    for item in items:
        row = rows.pop(item.subject_id, None)
        if row is None:
            db.add(TeachingAssignment(section_id=section.id, **item.model_dump()))
        else:
            row.staff_id = item.staff_id
    for row in rows.values():
        db.delete(row)
    db.flush()
    after = list(db.scalars(_assignments(section)))
    if before != [_summary(a) for a in after]:
        audit.record(
            db,
            actor,
            AuditAction.UPDATE,
            "section",
            section.id,
            f"Updated who teaches what in {section.grade_level.name} {section.name}",
            {"assignments": [before, [_summary(a) for a in after]]},
        )
    return [_read(a) for a in after]


def _summary(a: TeachingAssignment) -> dict[str, Any]:
    return {"subject": a.subject.code, "teacher": staff_name(a.staff)}


def my_teaching(db: Session, user: User, year_id: int | None) -> MyTeaching:
    """The user's sections and subjects in `year_id` (default: current)."""
    staff_id = staff_id_of(db, user)
    year = scope_year(db, year_id)
    if staff_id is None or year is None:
        return MyTeaching(academic_year_id=year, staff_id=staff_id, sections=[])
    sections: dict[int, TaughtSection] = {}

    def entry(section: Section) -> TaughtSection:
        if section.id not in sections:
            sections[section.id] = TaughtSection(
                section_id=section.id,
                section_name=section.name,
                grade_level_id=section.grade_level_id,
                grade_level_name=section.grade_level.name,
                is_class_teacher=section.class_teacher_id == staff_id,
                subjects=[],
            )
        return sections[section.id]

    for section in db.scalars(
        select(Section)
        .where(Section.academic_year_id == year, Section.class_teacher_id == staff_id)
        .options(selectinload(Section.grade_level))
    ):
        entry(section)
    for a in db.scalars(
        select(TeachingAssignment)
        .join(TeachingAssignment.section)
        .where(Section.academic_year_id == year, TeachingAssignment.staff_id == staff_id)
        .options(
            selectinload(TeachingAssignment.section).selectinload(Section.grade_level),
            selectinload(TeachingAssignment.subject),
        )
    ):
        entry(a.section).subjects.append(
            TaughtSubject(id=a.subject.id, code=a.subject.code, name=a.subject.name)
        )
    ordered = sorted(sections.values(), key=lambda s: (s.grade_level_name, s.section_name))
    for s in ordered:
        s.subjects.sort(key=lambda subject: subject.code)
    return MyTeaching(academic_year_id=year, staff_id=staff_id, sections=ordered)
