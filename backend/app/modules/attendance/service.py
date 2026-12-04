"""Daily student attendance (FR-ATT-1, FR-ATT-2). Services never commit.

Who is on the roll: the section's enrollments that had started by the date and had not ended
before it (`enrolled_on <= date`, and `left_on` empty or after the date). A transfer keeps the
enrollment and changes its section, so a transferred student appears in their new section.

Rules for saving a day (`save_day`):
- a teacher (`attendance:mark` without `attendance:manage`) only for their own sections
  (403 `out_of_scope`) and only from `attendance_edit_window_days` ago to today (403
  `edit_window_closed`); `attendance:manage` reaches any section and date of an open year;
- never in a closed year (409 `year_closed`), in the future (422 `in_future`, by the schema)
  or outside the academic year (422 `outside_year`);
- not on a weekly day off (422 `day_off`) unless the user has `attendance:manage` and sends
  `force`;
- one record per student on the roll: unknown or not enrolled on that date (422
  `not_enrolled`), twice (422 `duplicate`), and anyone left out (422 `records`/`missing`, with
  `details.missing` naming them);
- saving the same day again updates it; the audit record says how many statuses changed.
"""

import datetime as dt
from collections import Counter
from typing import Any

from sqlalchemy import Select, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core import audit, clock
from app.core.audit import AuditAction
from app.core.calendar import school_weekday
from app.core.errors import Forbidden, ValidationFailed
from app.core.permissions import Permission
from app.core.scope import ensure_section_in_scope, is_scoped
from app.modules.academics.service import ensure_year_open
from app.modules.attendance.models import AttendanceSession, AttendanceStatus, StudentAttendance
from app.modules.attendance.schemas import AttendanceDay, AttendanceRow, AttendanceSave
from app.modules.classes.models import Section
from app.modules.enrollments.models import Enrollment
from app.modules.settings.service import get_school_settings
from app.modules.students.models import Student
from app.modules.students.service import student_name
from app.modules.users.models import User


def _may_manage(user: User) -> bool:
    return not is_scoped(user, Permission.ATTENDANCE_MANAGE)


def _ensure_section(db: Session, user: User, section: Section) -> None:
    """403 `out_of_scope` for a teacher outside their sections; managers reach every one."""
    if not _may_manage(user):
        ensure_section_in_scope(db, user, section)


def enrolled_on(section_id: int, day: dt.date) -> Select[Enrollment]:
    """The section's roll on `day`, by roll number (unnumbered last), then name."""
    return (
        select(Enrollment)
        .join(Enrollment.student)
        .where(
            Enrollment.section_id == section_id,
            Enrollment.enrolled_on <= day,
            or_(Enrollment.left_on.is_(None), Enrollment.left_on > day),
        )
        .options(selectinload(Enrollment.student))
        .order_by(
            Enrollment.roll_no.asc().nulls_last(),
            Student.first_name,
            Student.father_name,
            Enrollment.id,
        )
    )


def _session(db: Session, section_id: int, day: dt.date) -> AttendanceSession | None:
    return db.scalars(
        select(AttendanceSession)
        .where(AttendanceSession.section_id == section_id, AttendanceSession.date == day)
        .options(selectinload(AttendanceSession.records), selectinload(AttendanceSession.taker))
    ).one_or_none()


def read_day(db: Session, user: User, section: Section, day: dt.date) -> AttendanceDay:
    """The roll on `day` with each student's status, or `taken: false`."""
    _ensure_section(db, user, section)
    session = _session(db, section.id, day)
    records = {r.enrollment_id: r for r in session.records} if session else {}
    rows = []
    for e in db.scalars(enrolled_on(section.id, day)):
        record = records.get(e.id)
        rows.append(
            AttendanceRow(
                enrollment_id=e.id,
                student_id=e.student_id,
                roll_no=e.roll_no,
                admission_no=e.student.admission_no,
                first_name=e.student.first_name,
                last_name=e.student.last_name,
                father_name=e.student.father_name,
                gender=e.student.gender,
                status=record.status if record else None,
                note=record.note if record else None,
            )
        )
    return AttendanceDay(
        section_id=section.id,
        date=day,
        taken=session is not None,
        taken_by=session.taker.full_name if session else None,
        taken_at=session.updated_at if session else None,
        is_day_off=school_weekday(day) in get_school_settings(db).week_days_off,
        students=rows,
    )


def _check_date(db: Session, user: User, section: Section, data: AttendanceSave) -> None:
    year = section.academic_year
    ensure_year_open(year)
    day = data.date
    if not year.start_date <= day <= year.end_date:
        raise ValidationFailed([{"field": "date", "code": "outside_year"}])
    settings = get_school_settings(db)
    manager = _may_manage(user)
    if not manager:
        earliest = clock.today() - dt.timedelta(days=settings.attendance_edit_window_days)
        if day < earliest:
            raise Forbidden(
                "Attendance for this date can no longer be changed by teachers.",
                code="edit_window_closed",
                details={
                    "window_days": settings.attendance_edit_window_days,
                    "earliest": earliest.isoformat(),
                },
            )
    if school_weekday(day) in settings.week_days_off and not (manager and data.force):
        raise ValidationFailed([{"field": "date", "code": "day_off"}])


def _check_records(roll: list[Enrollment], data: AttendanceSave) -> None:
    on_roll = {e.id for e in roll}
    errors: list[dict[str, str]] = []
    seen: set[int] = set()
    for index, record in enumerate(data.records):
        if record.enrollment_id in seen:
            errors.append({"field": f"records.{index}.enrollment_id", "code": "duplicate"})
        elif record.enrollment_id not in on_roll:
            errors.append({"field": f"records.{index}.enrollment_id", "code": "not_enrolled"})
        seen.add(record.enrollment_id)
    missing = [e for e in roll if e.id not in seen]
    if missing:
        errors.append({"field": "records", "code": "missing"})
    if errors:
        failure = ValidationFailed(errors)
        if missing:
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


def _counts(statuses: list[AttendanceStatus]) -> dict[str, int]:
    counted = Counter(statuses)
    return {status.value: counted[status] for status in AttendanceStatus if counted[status]}


def save_day(db: Session, *, actor: User, section: Section, data: AttendanceSave) -> AttendanceDay:
    """Create or replace the section's attendance for `data.date`; all or nothing."""
    _ensure_section(db, actor, section)
    _check_date(db, actor, section, data)
    day = data.date
    roll = list(db.scalars(enrolled_on(section.id, day)))
    _check_records(roll, data)

    session = _session(db, section.id, day)
    creating = session is None
    if session is None:
        session = AttendanceSession(section_id=section.id, date=day, taken_by=actor.id)
        db.add(session)
        db.flush()
    before = _counts([r.status for r in session.records])
    # A student's day may sit in another section's session (moved here that day): take it over.
    existing = {
        r.enrollment_id: r
        for r in db.scalars(
            select(StudentAttendance).where(
                StudentAttendance.date == day,
                StudentAttendance.enrollment_id.in_([r.enrollment_id for r in data.records]),
            )
        )
    }
    changed = 0
    for record in data.records:
        row = existing.get(record.enrollment_id)
        if row is None:
            db.add(
                StudentAttendance(
                    session_id=session.id,
                    enrollment_id=record.enrollment_id,
                    date=day,
                    status=record.status,
                    note=record.note,
                )
            )
            changed += 0 if creating else 1
            continue
        if row.status != record.status:
            changed += 1
        row.session_id = session.id
        row.status = record.status
        row.note = record.note
    session.taken_by = actor.id
    session.updated_at = clock.now_utc()
    db.flush()

    after = _counts([r.status for r in data.records])
    where = f"{section.grade_level.name} {section.name} on {day.isoformat()}"
    changes: dict[str, Any] = {"statuses": [None if creating else before, after]}
    if creating:
        totals = ", ".join(f"{count} {status}" for status, count in after.items())
        summary = f"Took attendance for {where}: {totals or 'nobody on the roll'}"
    else:
        summary = f"Updated attendance for {where}: {changed} status(es) changed"
        changes["statuses_changed"] = [None, changed]
    audit.record(
        db,
        actor,
        AuditAction.CREATE if creating else AuditAction.UPDATE,
        "attendance_session",
        session.id,
        summary,
        changes,
    )
    db.expire(session)
    return read_day(db, actor, section, day)
