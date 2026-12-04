"""Daily staff attendance (FR-ATT-6). Services never commit.

Who is expected on a date: active staff hired by then (or with no hire date), and staff who
have since left but had not yet (`left_on` after the date). Staff on leave may be recorded but
are not expected. Staff who left are not taken from their `left_on` onward, nor at all when the
date they left is unknown. A future date is refused (422 `in_future`, by the schema); saving the
same date again updates it.
"""

import datetime as dt
from collections import defaultdict
from typing import Any

from sqlalchemy import ColumnElement, and_, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core import audit
from app.core.audit import AuditAction
from app.core.calendar import period_of, school_weekday
from app.core.errors import NotFound, ValidationFailed
from app.modules.academics.models import AcademicYear
from app.modules.academics.service import get_current_year
from app.modules.attendance.models import AttendanceStatus, StaffAttendance
from app.modules.attendance.reports import (
    day_of_month,
    month_dates,
    months_of,
    percent_x100,
    status_counts,
)
from app.modules.attendance.schemas import (
    MonthSummary,
    RegisterDay,
    StaffAttendanceDay,
    StaffAttendanceRow,
    StaffAttendanceSave,
    StaffAttendanceSummary,
    StaffRegister,
    StaffRegisterRow,
)
from app.modules.settings.service import get_school_settings
from app.modules.staff.models import Staff, StaffStatus
from app.modules.staff.service import get_staff, staff_name
from app.modules.users.models import User

_BY_NAME = (Staff.first_name, Staff.last_name, Staff.id)


def _hired_by(day: dt.date) -> ColumnElement[bool]:
    return or_(Staff.hire_date.is_(None), Staff.hire_date <= day)


def _not_yet_left(day: dt.date) -> ColumnElement[bool]:
    """Left after `day`: they were still on the staff that day."""
    return and_(Staff.status == StaffStatus.LEFT, Staff.left_on > day)


def _expected(day: dt.date) -> ColumnElement[bool]:
    return and_(_hired_by(day), or_(Staff.status == StaffStatus.ACTIVE, _not_yet_left(day)))


def _allowed(day: dt.date) -> ColumnElement[bool]:
    """Expected, or on leave."""
    return and_(
        _hired_by(day),
        or_(Staff.status.in_([StaffStatus.ACTIVE, StaffStatus.ON_LEAVE]), _not_yet_left(day)),
    )


def _records_on(db: Session, day: dt.date) -> dict[int, StaffAttendance]:
    return {
        r.staff_id: r
        for r in db.scalars(
            select(StaffAttendance)
            .where(StaffAttendance.date == day)
            .options(selectinload(StaffAttendance.marker))
        )
    }


def read_day(db: Session, day: dt.date) -> StaffAttendanceDay:
    """Everyone who may be recorded on `day` (and anyone who was), by name."""
    records = _records_on(db, day)
    staff = db.scalars(
        select(Staff).where(or_(_allowed(day), Staff.id.in_(list(records)))).order_by(*_BY_NAME)
    )
    expected = set(db.scalars(select(Staff.id).where(_expected(day))))
    latest = max(records.values(), key=lambda r: r.updated_at, default=None)
    rows = []
    for s in staff:
        record = records.get(s.id)
        rows.append(
            StaffAttendanceRow(
                staff_id=s.id,
                staff_no=s.staff_no,
                first_name=s.first_name,
                last_name=s.last_name,
                staff_type=s.staff_type,
                staff_status=s.status,
                expected=s.id in expected,
                status=record.status if record else None,
                note=record.note if record else None,
            )
        )
    return StaffAttendanceDay(
        date=day,
        taken=bool(records),
        marked_by=latest.marker.full_name if latest else None,
        is_day_off=school_weekday(day) in get_school_settings(db).week_days_off,
        staff=rows,
    )


def save_day(db: Session, *, actor: User, data: StaffAttendanceSave) -> StaffAttendanceDay:
    """Create or replace the day; all or nothing."""
    day = data.date
    allowed = {s.id: s for s in db.scalars(select(Staff).where(_allowed(day)))}
    expected = list(db.scalars(select(Staff).where(_expected(day)).order_by(*_BY_NAME)))
    errors: list[dict[str, str]] = []
    seen: set[int] = set()
    for index, record in enumerate(data.records):
        if record.staff_id in seen:
            errors.append({"field": f"records.{index}.staff_id", "code": "duplicate"})
        elif record.staff_id not in allowed:
            errors.append({"field": f"records.{index}.staff_id", "code": "not_expected"})
        seen.add(record.staff_id)
    missing = [s for s in expected if s.id not in seen]
    if missing:
        errors.append({"field": "records", "code": "missing"})
    if errors:
        failure = ValidationFailed(errors)
        if missing:
            failure.details["missing"] = [
                {"staff_id": s.id, "staff_no": s.staff_no, "name": staff_name(s)} for s in missing
            ]
        raise failure

    existing = _records_on(db, day)
    creating = not existing
    changed = 0
    for record in data.records:
        row = existing.get(record.staff_id)
        if row is None:
            db.add(
                StaffAttendance(
                    staff_id=record.staff_id,
                    date=day,
                    status=record.status,
                    note=record.note,
                    marked_by=actor.id,
                )
            )
            changed += 0 if creating else 1
            continue
        if row.status != record.status:
            changed += 1
        row.status, row.note, row.marked_by = record.status, record.note, actor.id
    db.flush()

    after = status_counts(r.status for r in data.records).model_dump()
    after = {status: count for status, count in after.items() if count}
    changes: dict[str, Any]
    if creating:
        totals = ", ".join(f"{count} {status}" for status, count in after.items())
        summary = f"Took staff attendance for {day.isoformat()}: {totals or 'nobody'}"
        changes = {"statuses": [None, after]}
    else:
        summary = f"Updated staff attendance for {day.isoformat()}: {changed} status(es) changed"
        changes = {"statuses": [None, after], "statuses_changed": [None, changed]}
    audit.record(
        db,
        actor,
        AuditAction.CREATE if creating else AuditAction.UPDATE,
        "staff_attendance",
        None,
        summary,
        changes,
    )
    db.expire_all()
    return read_day(db, day)


def register(db: Session, *, year: int, month: int) -> StaffRegister:
    """Days of the month by staff member, with totals. A fixed number of queries."""
    settings = get_school_settings(db)
    calendar = settings.calendar.value
    start, end = month_dates(year, month, calendar)
    days = [start + dt.timedelta(days=n) for n in range((end - start).days + 1)]
    records: dict[int, dict[dt.date, AttendanceStatus]] = defaultdict(dict)
    for r in db.scalars(select(StaffAttendance).where(StaffAttendance.date.between(start, end))):
        records[r.staff_id][r.date] = r.status
    # On the staff for part of the month, or with a day recorded in it.
    staff = db.scalars(
        select(Staff)
        .where(
            or_(
                Staff.id.in_(list(records)),
                and_(
                    _hired_by(end),
                    or_(Staff.status != StaffStatus.LEFT, Staff.left_on > start),
                ),
            )
        )
        .order_by(*_BY_NAME)
    )
    taken = {d for mine in records.values() for d in mine}
    rows = []
    for s in staff:
        mine = records.get(s.id, {})
        absent = sum(1 for status in mine.values() if status == AttendanceStatus.ABSENT)
        rows.append(
            StaffRegisterRow(
                staff_id=s.id,
                staff_no=s.staff_no,
                first_name=s.first_name,
                last_name=s.last_name,
                staff_type=s.staff_type,
                statuses=[mine.get(day) for day in days],
                totals=status_counts(mine.values()),
                days_taken=len(mine),
                absence_percent_x100=percent_x100(absent, len(mine)),
            )
        )
    return StaffRegister(
        calendar=calendar,
        year=year,
        month=month,
        start_date=start,
        end_date=end,
        days=[
            RegisterDay(
                date=day,
                day=day_of_month(day, calendar),
                weekday=school_weekday(day),
                is_day_off=school_weekday(day) in settings.week_days_off,
                taken=day in taken,
            )
            for day in days
        ],
        staff=rows,
    )


def summary(db: Session, staff_id: int, year_id: int | None) -> StaffAttendanceSummary:
    """Counts per status for each month of an academic year (default: current)."""
    get_staff(db, staff_id)
    year = db.get(AcademicYear, year_id) if year_id is not None else get_current_year(db)
    if year is None:
        raise NotFound("Academic year not found.")
    calendar = get_school_settings(db).calendar.value
    rows = list(
        db.scalars(
            select(StaffAttendance).where(
                StaffAttendance.staff_id == staff_id,
                StaffAttendance.date.between(year.start_date, year.end_date),
            )
        )
    )
    by_month: dict[tuple[int, int], list[AttendanceStatus]] = defaultdict(list)
    for r in rows:
        by_month[period_of(r.date, calendar)].append(r.status)
    statuses = [r.status for r in rows]
    return StaffAttendanceSummary(
        staff_id=staff_id,
        academic_year_id=year.id,
        calendar=calendar,
        months=[
            MonthSummary(
                year=y,
                month=m,
                days_taken=len(by_month[(y, m)]),
                **status_counts(by_month[(y, m)]).model_dump(),
            )
            for y, m in months_of(year, calendar)
        ],
        totals=status_counts(statuses),
        days_taken=len(statuses),
        absence_percent_x100=percent_x100(statuses.count(AttendanceStatus.ABSENT), len(statuses)),
    )
