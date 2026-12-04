"""Periods and the weekly timetable (FR-TCH-3…5). Services never commit.

Rules:
- period times in one shift (or among the periods for every shift) may not overlap;
- a timetable entry may not fall on a weekly day off, in a break, in another shift's
  period, or twice in one slot; its subject must be in the grade's curriculum and have a
  teacher assigned in the section, who becomes the entry's teacher;
- a teacher is never in two sections in the same period: a clash is 409
  `timetable_conflict` with `details.conflicts = [{day_of_week, period_id, section_id,
  section_name, staff_id}]` and nothing is saved;
- replacing a section's grid checks all of it first; nothing changes in a closed year.
"""

from collections.abc import Iterable
from datetime import time
from typing import Any

from sqlalchemy import Select, delete, func, select
from sqlalchemy.orm import Session, selectinload

from app.core import audit
from app.core.audit import AuditAction
from app.core.db import delete_or_conflict
from app.core.errors import Conflict, NotFound, ValidationFailed
from app.core.pagination import Page, PageParams, paginate
from app.core.scope import scope_year, staff_id_of
from app.modules.academics.service import ensure_year_open
from app.modules.classes.models import Section, Shift
from app.modules.settings.service import get_school_settings
from app.modules.staff.models import Staff
from app.modules.staff.service import staff_name
from app.modules.subjects.models import GradeSubject
from app.modules.teaching.models import TeachingAssignment
from app.modules.timetable.models import Period, TimetableEntry
from app.modules.timetable.schemas import (
    EntryItem,
    EntryRead,
    PeriodCreate,
    PeriodRead,
    PeriodUpdate,
)
from app.modules.users.models import User

PERIOD_FIELDS = ("shift_id", "name", "sort_order", "start_time", "end_time", "is_break")


# --- periods ----------------------------------------------------------------------------------


def get_period(db: Session, period_id: int) -> Period:
    period = db.get(Period, period_id)
    if period is None:
        raise NotFound("Period not found.")
    return period


def list_periods(db: Session, params: PageParams, *, shift_id: int | None) -> Page[PeriodRead]:
    """In order; with `shift_id`, that shift's periods and those for every shift."""
    stmt = select(Period)
    if shift_id is not None:
        stmt = stmt.where((Period.shift_id == shift_id) | Period.shift_id.is_(None))
    stmt = stmt.order_by(Period.sort_order, Period.start_time, Period.id)
    return paginate(db, stmt, params).map(PeriodRead.model_validate)


def _check_overlap(
    db: Session, *, shift_id: int | None, start: time, end: time, exclude_id: int | None
) -> None:
    stmt = select(Period).where(
        Period.shift_id.is_(None) if shift_id is None else Period.shift_id == shift_id,
        Period.start_time < end,
        Period.end_time > start,
    )
    if exclude_id is not None:
        stmt = stmt.where(Period.id != exclude_id)
    clash = db.scalars(stmt).first()
    if clash is not None:
        raise Conflict(
            f"These times overlap period '{clash.name}'.",
            code="date_overlap",
            details={"field": "start_time", "other_id": clash.id, "other_name": clash.name},
        )


def create_period(db: Session, *, actor: User, data: PeriodCreate) -> Period:
    if data.shift_id is not None and db.get(Shift, data.shift_id) is None:
        raise ValidationFailed([{"field": "shift_id", "code": "not_found"}])
    _check_overlap(
        db, shift_id=data.shift_id, start=data.start_time, end=data.end_time, exclude_id=None
    )
    position = data.sort_order
    if position is None:
        last = db.scalar(
            select(func.max(Period.sort_order)).where(
                Period.shift_id.is_(None)
                if data.shift_id is None
                else Period.shift_id == data.shift_id
            )
        )
        position = 1 if last is None else last + 1
    period = Period(**data.model_dump(exclude={"sort_order"}), sort_order=position)
    db.add(period)
    db.flush()
    audit.record(
        db,
        actor,
        AuditAction.CREATE,
        "period",
        period.id,
        f"Added period '{period.name}'",
        audit.diff({}, audit.snapshot(period, PERIOD_FIELDS)),
    )
    return period


def update_period(db: Session, *, actor: User, period: Period, changes: PeriodUpdate) -> Period:
    data = changes.model_dump(exclude_unset=True)
    missing = [{"field": f, "code": "required"} for f, v in data.items() if v is None]
    if missing:
        raise ValidationFailed(missing)
    start = data.get("start_time", period.start_time)
    end = data.get("end_time", period.end_time)
    if end <= start:
        raise ValidationFailed([{"field": "end_time", "code": "end_before_start"}])
    _check_overlap(db, shift_id=period.shift_id, start=start, end=end, exclude_id=period.id)
    if data.get("is_break") and not period.is_break:
        used = db.scalars(
            select(TimetableEntry.id).where(TimetableEntry.period_id == period.id)
        ).first()
        if used is not None:
            raise Conflict("Lessons are planned in this period.", code="has_dependents")
    before = audit.snapshot(period, PERIOD_FIELDS)
    for field, value in data.items():
        setattr(period, field, value)
    db.flush()
    changed = audit.diff(before, audit.snapshot(period, PERIOD_FIELDS))
    if changed:
        audit.record(
            db,
            actor,
            AuditAction.UPDATE,
            "period",
            period.id,
            f"Updated period '{period.name}'",
            changed,
        )
    return period


def delete_period(db: Session, *, actor: User, period: Period) -> None:
    period_id, name = period.id, period.name
    delete_or_conflict(db, period, "period")
    audit.record(db, actor, AuditAction.DELETE, "period", period_id, f"Deleted period '{name}'")


# --- reading timetables -----------------------------------------------------------------------


def _entries() -> Select[TimetableEntry]:
    return (
        select(TimetableEntry)
        .join(TimetableEntry.period)
        .options(
            selectinload(TimetableEntry.period),
            selectinload(TimetableEntry.section).selectinload(Section.grade_level),
            selectinload(TimetableEntry.subject),
            selectinload(TimetableEntry.staff),
        )
        .order_by(
            TimetableEntry.day_of_week, Period.sort_order, Period.start_time, TimetableEntry.id
        )
    )


def entry_read(e: TimetableEntry) -> EntryRead:
    return EntryRead(
        day_of_week=e.day_of_week,
        period_id=e.period_id,
        period_name=e.period.name,
        start_time=e.period.start_time,
        end_time=e.period.end_time,
        section_id=e.section_id,
        section_name=e.section.name,
        grade_level_name=e.section.grade_level.name,
        subject_id=e.subject_id,
        subject_code=e.subject.code,
        subject_name=e.subject.name,
        staff_id=e.staff_id,
        staff_name=staff_name(e.staff),
    )


def section_timetable(db: Session, section: Section, params: PageParams) -> Page[EntryRead]:
    """By day, then period."""
    stmt = _entries().where(TimetableEntry.section_id == section.id)
    return paginate(db, stmt, params).map(entry_read)


def staff_timetable(
    db: Session, staff_id: int | None, year_id: int | None, params: PageParams
) -> Page[EntryRead]:
    """A teacher's week in `year_id` (default: current); empty without a staff record."""
    year = scope_year(db, year_id)
    stmt = _entries().where(
        TimetableEntry.staff_id == (staff_id or 0), TimetableEntry.academic_year_id == (year or 0)
    )
    return paginate(db, stmt, params).map(entry_read)


def my_timetable(
    db: Session, user: User, year_id: int | None, params: PageParams
) -> Page[EntryRead]:
    return staff_timetable(db, staff_id_of(db, user), year_id, params)


def get_staff(db: Session, staff_id: int) -> Staff:
    staff = db.get(Staff, staff_id)
    if staff is None:
        raise NotFound("Staff member not found.")
    return staff


# --- clashes ----------------------------------------------------------------------------------


def staff_conflicts(
    db: Session,
    *,
    year_id: int,
    slots: Iterable[tuple[int, int, int]],
    exclude_section_id: int,
) -> list[dict[str, Any]]:
    """Places where a teacher would be in two sections: `slots` are (staff_id, day, period)
    planned for `exclude_section_id`; returns the other sections' entries in the same slots."""
    wanted = set(slots)
    if not wanted:
        return []
    staff_ids = {s for s, _, _ in wanted}
    others = db.scalars(
        select(TimetableEntry)
        .where(
            TimetableEntry.academic_year_id == year_id,
            TimetableEntry.section_id != exclude_section_id,
            TimetableEntry.staff_id.in_(staff_ids),
        )
        .options(selectinload(TimetableEntry.section).selectinload(Section.grade_level))
    )
    conflicts = [
        {
            "day_of_week": e.day_of_week,
            "period_id": e.period_id,
            "section_id": e.section_id,
            "section_name": f"{e.section.grade_level.name} {e.section.name}",
            "staff_id": e.staff_id,
        }
        for e in others
        if (e.staff_id, e.day_of_week, e.period_id) in wanted
    ]
    return sorted(conflicts, key=lambda c: (c["day_of_week"], c["period_id"], c["section_id"]))


def raise_conflicts(conflicts: list[dict[str, Any]]) -> None:
    if conflicts:
        raise Conflict(
            "A teacher would be in two sections at the same time.",
            code="timetable_conflict",
            details={"conflicts": conflicts},
        )


# --- replacing a section's timetable ----------------------------------------------------------


def replace_timetable(
    db: Session, *, actor: User, section: Section, items: list[EntryItem]
) -> list[EntryRead]:
    """Make `items` the section's whole week. Each subject's teacher comes from the section's
    teaching assignments. Nothing changes if any item is refused or a teacher would clash."""
    ensure_year_open(section.academic_year)
    days_off = set(get_school_settings(db).week_days_off)
    periods = {
        p.id: p
        for p in db.scalars(select(Period).where(Period.id.in_({i.period_id for i in items})))
    }
    curriculum = set(
        db.scalars(
            select(GradeSubject.subject_id).where(
                GradeSubject.grade_level_id == section.grade_level_id
            )
        )
    )
    teachers = {
        a.subject_id: a.staff_id
        for a in db.scalars(
            select(TeachingAssignment).where(TeachingAssignment.section_id == section.id)
        )
    }
    errors: list[dict[str, Any]] = []
    seen: set[tuple[int, int]] = set()
    for index, item in enumerate(items):
        period = periods.get(item.period_id)
        if item.day_of_week in days_off:
            errors.append({"field": f"{index}.day_of_week", "code": "day_off"})
        if (item.day_of_week, item.period_id) in seen:
            errors.append({"field": f"{index}.period_id", "code": "duplicate"})
        seen.add((item.day_of_week, item.period_id))
        if period is None:
            errors.append({"field": f"{index}.period_id", "code": "not_found"})
        elif period.is_break:
            errors.append({"field": f"{index}.period_id", "code": "break_period"})
        elif (
            period.shift_id is not None
            and section.shift_id is not None
            and period.shift_id != section.shift_id
        ):
            errors.append({"field": f"{index}.period_id", "code": "other_shift"})
        if item.subject_id not in curriculum:
            errors.append({"field": f"{index}.subject_id", "code": "not_in_curriculum"})
        elif item.subject_id not in teachers:
            errors.append({"field": f"{index}.subject_id", "code": "no_teacher"})
    if errors:
        raise ValidationFailed(errors)

    planned = [(teachers[i.subject_id], i.day_of_week, i.period_id) for i in items]
    raise_conflicts(
        staff_conflicts(
            db, year_id=section.academic_year_id, slots=planned, exclude_section_id=section.id
        )
    )

    before = len(
        db.scalars(select(TimetableEntry.id).where(TimetableEntry.section_id == section.id)).all()
    )
    # Delete first in its own statement so the unique slots are free for the new rows.
    db.execute(delete(TimetableEntry).where(TimetableEntry.section_id == section.id))
    for item in items:
        db.add(
            TimetableEntry(
                academic_year_id=section.academic_year_id,
                section_id=section.id,
                day_of_week=item.day_of_week,
                period_id=item.period_id,
                subject_id=item.subject_id,
                staff_id=teachers[item.subject_id],
            )
        )
    db.flush()
    audit.record(
        db,
        actor,
        AuditAction.UPDATE,
        "section",
        section.id,
        f"Updated the timetable of {section.grade_level.name} {section.name}",
        {"timetable_entries": [before, len(items)]},
    )
    return [
        entry_read(e) for e in db.scalars(_entries().where(TimetableEntry.section_id == section.id))
    ]


# --- keeping the timetable in step with teaching assignments ---------------------------------


def apply_assignment_changes(
    db: Session, *, section: Section, new_teachers: dict[int, int]
) -> None:
    """Called before a section's teaching assignments are replaced: `new_teachers` maps each
    subject to its new teacher. Entries of a subject whose teacher changes move to the new
    teacher; a clash refuses the whole change (409 `timetable_conflict`), and a subject still
    in the timetable cannot lose its teacher (409 `in_timetable`)."""
    entries = list(
        db.scalars(select(TimetableEntry).where(TimetableEntry.section_id == section.id))
    )
    orphaned = sorted({e.subject_id for e in entries if e.subject_id not in new_teachers})
    if orphaned:
        raise Conflict(
            "Some subjects are in the timetable; take them out of it first.",
            code="in_timetable",
            details={"subject_ids": orphaned},
        )
    moving = [e for e in entries if new_teachers[e.subject_id] != e.staff_id]
    planned = [(new_teachers[e.subject_id], e.day_of_week, e.period_id) for e in moving]
    raise_conflicts(
        staff_conflicts(
            db, year_id=section.academic_year_id, slots=planned, exclude_section_id=section.id
        )
    )
    for e in moving:
        e.staff_id = new_teachers[e.subject_id]
    db.flush()
