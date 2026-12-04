"""Grade levels, shifts and sections (FR-ACA-3…5). Services never commit.

Rules:
- grade names and level numbers are unique; shift names are unique; a shift's end time is
  after its start time when both are given;
- a section name is unique within its academic year and grade (409 `duplicate`);
- sections of a closed year cannot be created, changed or deleted (409 `year_closed`); a
  section stays in the year it was created in;
- deleting a grade, shift or section that other records point to is refused
  (`has_dependents`, decided by the database's ON DELETE RESTRICT).
"""

from collections.abc import Sequence
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.orm import QueryableAttribute, Session, contains_eager

from app.core import audit
from app.core.audit import AuditAction
from app.core.db import Base, delete_or_conflict
from app.core.errors import Conflict, NotFound, ValidationFailed
from app.core.languages import Language
from app.core.pagination import Page, PageParams, paginate, sort_order
from app.modules.academics.models import AcademicYear
from app.modules.academics.service import ensure_year_open
from app.modules.classes.models import GradeLevel, Section, SectionGender, Shift
from app.modules.classes.schemas import (
    GradeLevelCreate,
    GradeLevelRead,
    GradeLevelUpdate,
    SectionCreate,
    SectionRead,
    SectionUpdate,
    ShiftCreate,
    ShiftRead,
    ShiftUpdate,
)
from app.modules.enrollments.models import Enrollment, EnrollmentStatus
from app.modules.settings.service import get_school_settings
from app.modules.users.models import User

GRADE_FIELDS = ("name", "level_number")
SHIFT_FIELDS = ("name", "start_time", "end_time")
SECTION_FIELDS = (
    "academic_year_id",
    "grade_level_id",
    "name",
    "shift_id",
    "gender",
    "capacity",
    "room",
)


def _required(data: dict[str, Any], fields: Sequence[str]) -> None:
    """PATCH: these fields may be left out but not set to null."""
    missing = [{"field": f, "code": "required"} for f in fields if f in data and data[f] is None]
    if missing:
        raise ValidationFailed(missing)


def _unique(
    db: Session, column: QueryableAttribute[Any], value: object, exclude: Base | None, what: str
) -> None:
    """409 `duplicate` naming the field when another row already has `value` (the column is
    unique, so at most one row matches)."""
    clash = db.scalars(select(column.class_).where(column == value)).first()
    if clash is not None and clash is not exclude:
        raise Conflict(
            f"A {what} with this {column.key.replace('_', ' ')} exists.",
            code="duplicate",
            details={"field": column.key},
        )


def _changed(
    db: Session, actor: User, entity: str, obj: Any, before: dict[str, Any], summary: str
) -> None:
    db.flush()
    changes = audit.diff(before, audit.snapshot(obj, before.keys()))
    if changes:
        audit.record(db, actor, AuditAction.UPDATE, entity, obj.id, summary, changes)


def _created(
    db: Session, actor: User | None, entity: str, obj: Any, fields: Sequence[str], summary: str
) -> None:
    db.flush()
    audit.record(
        db,
        actor,
        AuditAction.CREATE,
        entity,
        obj.id,
        summary,
        audit.diff({}, audit.snapshot(obj, fields)),
    )


# --- grade levels -----------------------------------------------------------------------------


def get_grade(db: Session, grade_id: int) -> GradeLevel:
    grade = db.get(GradeLevel, grade_id)
    if grade is None:
        raise NotFound("Grade level not found.")
    return grade


def list_grades(db: Session, params: PageParams) -> Page[GradeLevelRead]:
    stmt = select(GradeLevel).order_by(GradeLevel.level_number, GradeLevel.id)
    return paginate(db, stmt, params).map(GradeLevelRead.model_validate)


def create_grade(db: Session, *, actor: User, data: GradeLevelCreate) -> GradeLevel:
    _unique(db, GradeLevel.name, data.name, None, "grade level")
    _unique(db, GradeLevel.level_number, data.level_number, None, "grade level")
    grade = GradeLevel(name=data.name, level_number=data.level_number)
    db.add(grade)
    _created(db, actor, "grade_level", grade, GRADE_FIELDS, f"Created grade level '{grade.name}'")
    return grade


def update_grade(
    db: Session, *, actor: User, grade: GradeLevel, changes: GradeLevelUpdate
) -> GradeLevel:
    data = changes.model_dump(exclude_unset=True)
    _required(data, GRADE_FIELDS)
    if "name" in data:
        _unique(db, GradeLevel.name, data["name"], grade, "grade level")
    if "level_number" in data:
        _unique(db, GradeLevel.level_number, data["level_number"], grade, "grade level")
    before = audit.snapshot(grade, GRADE_FIELDS)
    for field, value in data.items():
        setattr(grade, field, value)
    _changed(db, actor, "grade_level", grade, before, f"Updated grade level '{grade.name}'")
    return grade


def delete_grade(db: Session, *, actor: User, grade: GradeLevel) -> None:
    grade_id, name = grade.id, grade.name
    delete_or_conflict(db, grade, "grade level")
    audit.record(
        db, actor, AuditAction.DELETE, "grade_level", grade_id, f"Deleted grade level '{name}'"
    )


# --- shifts -----------------------------------------------------------------------------------


def get_shift(db: Session, shift_id: int) -> Shift:
    shift = db.get(Shift, shift_id)
    if shift is None:
        raise NotFound("Shift not found.")
    return shift


def list_shifts(db: Session, params: PageParams) -> Page[ShiftRead]:
    """By start time (shifts without one last), then in the order they were added."""
    stmt = select(Shift).order_by(Shift.start_time.asc().nulls_last(), Shift.id)
    return paginate(db, stmt, params).map(ShiftRead.model_validate)


def create_shift(db: Session, *, actor: User, data: ShiftCreate) -> Shift:
    _unique(db, Shift.name, data.name, None, "shift")
    shift = Shift(name=data.name, start_time=data.start_time, end_time=data.end_time)
    db.add(shift)
    _created(db, actor, "shift", shift, SHIFT_FIELDS, f"Created shift '{shift.name}'")
    return shift


def update_shift(db: Session, *, actor: User, shift: Shift, changes: ShiftUpdate) -> Shift:
    data = changes.model_dump(exclude_unset=True)
    _required(data, ["name"])
    if "name" in data:
        _unique(db, Shift.name, data["name"], shift, "shift")
    start = data.get("start_time", shift.start_time)
    end = data.get("end_time", shift.end_time)
    if start is not None and end is not None and end <= start:
        raise ValidationFailed([{"field": "end_time", "code": "end_before_start"}])
    before = audit.snapshot(shift, SHIFT_FIELDS)
    for field, value in data.items():
        setattr(shift, field, value)
    _changed(db, actor, "shift", shift, before, f"Updated shift '{shift.name}'")
    return shift


def delete_shift(db: Session, *, actor: User, shift: Shift) -> None:
    shift_id, name = shift.id, shift.name
    delete_or_conflict(db, shift, "shift")
    audit.record(db, actor, AuditAction.DELETE, "shift", shift_id, f"Deleted shift '{name}'")


# --- sections ---------------------------------------------------------------------------------

SECTION_SORT: dict[str, QueryableAttribute[Any]] = {
    "grade": GradeLevel.level_number,
    "name": Section.name,
}


def _sections() -> Select[Section]:
    """Sections with their year, grade and shift loaded in the same query."""
    return (
        select(Section)
        .join(Section.academic_year)
        .join(Section.grade_level)
        .outerjoin(Section.shift)
        .outerjoin(Section.class_teacher)
        .options(
            contains_eager(Section.academic_year),
            contains_eager(Section.grade_level),
            contains_eager(Section.shift),
            contains_eager(Section.class_teacher),
        )
    )


def enrolled_counts(db: Session, section_ids: list[int]) -> dict[int, int]:
    """Active enrollments per section, in one query."""
    if not section_ids:
        return {}
    rows = db.execute(
        select(Enrollment.section_id, func.count())
        .where(
            Enrollment.section_id.in_(section_ids),
            Enrollment.status == EnrollmentStatus.ACTIVE,
        )
        .group_by(Enrollment.section_id)
    )
    return {section_id: count for section_id, count in rows}


def section_read(db: Session, section: Section) -> SectionRead:
    return _section_read(section, enrolled_counts(db, [section.id]).get(section.id, 0))


def _section_read(section: Section, enrolled: int) -> SectionRead:
    return SectionRead(
        id=section.id,
        academic_year_id=section.academic_year_id,
        academic_year_name=section.academic_year.name,
        grade_level_id=section.grade_level_id,
        grade_level_name=section.grade_level.name,
        grade_level_number=section.grade_level.level_number,
        name=section.name,
        shift_id=section.shift_id,
        shift_name=section.shift.name if section.shift is not None else None,
        gender=section.gender,
        capacity=section.capacity,
        room=section.room,
        enrolled_count=enrolled,
        class_teacher_id=section.class_teacher_id,
        class_teacher_name=(
            " ".join(
                p for p in (section.class_teacher.first_name, section.class_teacher.last_name) if p
            )
            if section.class_teacher
            else None
        ),
        created_at=section.created_at,
        updated_at=section.updated_at,
    )


def get_section(db: Session, section_id: int) -> Section:
    section = db.scalars(_sections().where(Section.id == section_id)).one_or_none()
    if section is None:
        raise NotFound("Section not found.")
    return section


def list_sections(
    db: Session,
    params: PageParams,
    *,
    academic_year_id: int | None = None,
    grade_level_id: int | None = None,
    shift_id: int | None = None,
    gender: SectionGender | None = None,
    sort: str | None = None,
) -> Page[SectionRead]:
    """By grade, then name, by default; ties are broken by grade, name and id."""
    stmt = _sections()
    if academic_year_id is not None:
        stmt = stmt.where(Section.academic_year_id == academic_year_id)
    if grade_level_id is not None:
        stmt = stmt.where(Section.grade_level_id == grade_level_id)
    if shift_id is not None:
        stmt = stmt.where(Section.shift_id == shift_id)
    if gender is not None:
        stmt = stmt.where(Section.gender == gender)
    stmt = stmt.order_by(
        *sort_order(sort, SECTION_SORT, default="grade"),
        GradeLevel.level_number,
        Section.name,
        Section.id,
    )
    page = paginate(db, stmt, params)
    counts = enrolled_counts(db, [section.id for section in page.items])
    return page.map(lambda section: _section_read(section, counts.get(section.id, 0)))


def _referenced[M: Base](db: Session, model: type[M], obj_id: int, field: str) -> M:
    """The row a request body points to, or a 422 `not_found` on that field."""
    obj = db.get(model, obj_id)
    if obj is None:
        raise ValidationFailed([{"field": field, "code": "not_found"}])
    return obj


def _check_section_name(
    db: Session, *, year_id: int, grade_id: int, name: str, exclude_id: int | None
) -> None:
    stmt = select(Section.id).where(
        Section.academic_year_id == year_id,
        Section.grade_level_id == grade_id,
        Section.name == name,
    )
    if exclude_id is not None:
        stmt = stmt.where(Section.id != exclude_id)
    if db.scalars(stmt).first() is not None:
        raise Conflict(
            "This grade already has a section with this name in this year.",
            code="duplicate",
            details={"field": "name"},
        )


def create_section(db: Session, *, actor: User, data: SectionCreate) -> Section:
    year = _referenced(db, AcademicYear, data.academic_year_id, "academic_year_id")
    ensure_year_open(year)
    grade = _referenced(db, GradeLevel, data.grade_level_id, "grade_level_id")
    if data.shift_id is not None:
        _referenced(db, Shift, data.shift_id, "shift_id")
    _check_section_name(db, year_id=year.id, grade_id=grade.id, name=data.name, exclude_id=None)
    section = Section(**data.model_dump())
    db.add(section)
    _created(
        db,
        actor,
        "section",
        section,
        SECTION_FIELDS,
        f"Created section '{grade.name} {section.name}' in '{year.name}'",
    )
    return get_section(db, section.id)


def update_section(
    db: Session, *, actor: User, section: Section, changes: SectionUpdate
) -> Section:
    ensure_year_open(section.academic_year)
    data = changes.model_dump(exclude_unset=True)
    _required(data, ["grade_level_id", "name", "gender"])
    if "grade_level_id" in data:
        _referenced(db, GradeLevel, data["grade_level_id"], "grade_level_id")
    if data.get("shift_id") is not None:
        _referenced(db, Shift, data["shift_id"], "shift_id")
    _check_section_name(
        db,
        year_id=section.academic_year_id,
        grade_id=data.get("grade_level_id", section.grade_level_id),
        name=data.get("name", section.name),
        exclude_id=section.id,
    )
    before = audit.snapshot(section, SECTION_FIELDS)
    for field, value in data.items():
        setattr(section, field, value)
    _changed(db, actor, "section", section, before, f"Updated section '{section.name}'")
    db.expire(section)  # reload grade and shift names after a change of grade or shift
    return get_section(db, section.id)


def delete_section(db: Session, *, actor: User, section: Section) -> None:
    ensure_year_open(section.academic_year)
    section_id, name, year = section.id, section.name, section.academic_year.name
    delete_or_conflict(db, section, "section")
    audit.record(
        db,
        actor,
        AuditAction.DELETE,
        "section",
        section_id,
        f"Deleted section '{name}' from '{year}'",
    )


# --- reference data (CLI seed-reference) ------------------------------------------------------

_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
_GRADE_NAMES = {
    Language.EN: lambda n: f"Grade {n}",
    Language.FA: lambda n: f"صنف {str(n).translate(_DIGITS)}",
    Language.PS: lambda n: f"ټولګی {str(n).translate(_DIGITS)}",
}
# Each shift under its name in every language, so a re-run in another language adds nothing.
_SHIFT_NAMES = [
    {Language.EN: "Morning", Language.FA: "صبح", Language.PS: "سهار"},
    {Language.EN: "Afternoon", Language.FA: "بعد از ظهر", Language.PS: "ماسپښین"},
]


def seed_reference(db: Session) -> tuple[int, int]:
    """Grades 1-12 and a morning and an afternoon shift, named in the school's default
    language. Idempotent: a grade is added only when its level number is missing, a shift only
    when none of its names exists. Returns (grades added, shifts added)."""
    language = get_school_settings(db).default_language
    levels = set(db.scalars(select(GradeLevel.level_number)))
    names = set(db.scalars(select(GradeLevel.name)))
    grades = 0
    for n in range(1, 13):
        name = _GRADE_NAMES[language](n)
        if n in levels or name in names:
            continue
        grade = GradeLevel(name=name, level_number=n)
        db.add(grade)
        _created(db, None, "grade_level", grade, GRADE_FIELDS, f"Created grade level '{name}'")
        grades += 1
    shift_names = set(db.scalars(select(Shift.name)))
    shifts = 0
    for translations in _SHIFT_NAMES:
        if shift_names & set(translations.values()):
            continue
        shift = Shift(name=translations[language])
        db.add(shift)
        _created(db, None, "shift", shift, SHIFT_FIELDS, f"Created shift '{shift.name}'")
        shifts += 1
    return grades, shifts
