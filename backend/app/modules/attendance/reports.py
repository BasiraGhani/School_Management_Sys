"""Attendance registers and summaries (FR-ATT-3…5, ARCHITECTURE.md §10). Read-only.

A student's absence percentage is the days marked `absent` divided by the days attendance was
taken for them, in hundredths, rounded half up. Saving a day must cover everyone on the roll
(P5-01), so the days taken for a student are exactly the days their section took attendance
while they were enrolled; counting the student's own records also follows them through a
transfer. `late` counts as attending; `sick` and `leave` are recorded but not absences.
"""

import datetime as dt
from collections import Counter, defaultdict
from collections.abc import Iterable
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import Select, false, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.calendar import month_range, period_of, school_weekday, to_jalali
from app.core.errors import NotFound, ValidationFailed
from app.core.pagination import Page, PageParams, paginate
from app.core.permissions import Permission
from app.core.scope import ensure_student_in_scope, is_scoped, teacher_section_ids
from app.modules.academics.models import AcademicYear
from app.modules.academics.service import get_current_year
from app.modules.attendance.models import AttendanceSession, AttendanceStatus, StudentAttendance
from app.modules.attendance.schemas import (
    AttendanceRegister,
    MonthSummary,
    RegisterDay,
    RegisterStudent,
    SectionDaySummary,
    StatusCounts,
    StudentAttendanceSummary,
)
from app.modules.attendance.service import ensure_section
from app.modules.classes.models import GradeLevel, Section
from app.modules.enrollments.models import Enrollment
from app.modules.settings.service import get_school_settings
from app.modules.students.models import Student
from app.modules.users.models import User


def percent_x100(absent: int, taken: int) -> int:
    """`absent / taken * 100` in hundredths, rounded half up; 0 when nothing was taken."""
    if taken == 0:
        return 0
    value = Decimal(absent * 10000) / Decimal(taken)
    return int(value.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def status_counts(statuses: Iterable[AttendanceStatus]) -> StatusCounts:
    counted = Counter(statuses)
    return StatusCounts(**{status.value: counted[status] for status in AttendanceStatus})


def absence_percents_x100(db: Session, enrollment_ids: Iterable[int]) -> dict[int, int]:
    """Absence percentages of many enrollments in one query (0 for those without any day)."""
    ids = list(enrollment_ids)
    found = {
        enrollment_id: percent_x100(absent, taken)
        for enrollment_id, taken, absent in db.execute(
            select(
                StudentAttendance.enrollment_id,
                func.count(StudentAttendance.id),
                func.count(StudentAttendance.id).filter(
                    StudentAttendance.status == AttendanceStatus.ABSENT
                ),
            )
            .where(StudentAttendance.enrollment_id.in_(ids))
            .group_by(StudentAttendance.enrollment_id)
        )
    }
    return {i: found.get(i, 0) for i in ids}


def absence_percent_x100(db: Session, enrollment: Enrollment) -> int:
    """The enrollment's absence percentage for its year, in hundredths (for the results
    engine, ARCHITECTURE.md §10)."""
    return absence_percents_x100(db, [enrollment.id])[enrollment.id]


# --- monthly register -------------------------------------------------------------------------


def month_dates(year: int, month: int, calendar: str) -> tuple[dt.date, dt.date]:
    try:
        return month_range(year, month, calendar)
    except ValueError:
        raise ValidationFailed([{"field": "year", "code": "invalid"}]) from None


def day_of_month(day: dt.date, calendar: str) -> int:
    return to_jalali(day).day if calendar == "jalali" else day.day


def register(
    db: Session, user: User, section: Section, *, year: int, month: int
) -> AttendanceRegister:
    """Days of the month by students, with each status and per-student totals. A bounded
    number of queries, whatever the size of the section."""
    ensure_section(db, user, section)
    settings = get_school_settings(db)
    calendar = settings.calendar.value
    start, end = month_dates(year, month, calendar)
    days = [start + dt.timedelta(days=n) for n in range((end - start).days + 1)]

    sessions = {
        s.date
        for s in db.scalars(
            select(AttendanceSession).where(
                AttendanceSession.section_id == section.id,
                AttendanceSession.date.between(start, end),
            )
        )
    }
    records: dict[int, dict[dt.date, AttendanceStatus]] = defaultdict(dict)
    for record in db.scalars(
        select(StudentAttendance)
        .join(StudentAttendance.session)
        .where(
            AttendanceSession.section_id == section.id,
            StudentAttendance.date.between(start, end),
        )
    ):
        records[record.enrollment_id][record.date] = record.status

    # On the roll for part of the month, or with a day recorded here (moved away since).
    enrollments = db.scalars(
        select(Enrollment)
        .join(Enrollment.student)
        .where(
            or_(
                Enrollment.id.in_(list(records)),
                (Enrollment.section_id == section.id)
                & (Enrollment.enrolled_on <= end)
                & (or_(Enrollment.left_on.is_(None), Enrollment.left_on > start)),
            )
        )
        .options(selectinload(Enrollment.student))
        .order_by(
            Enrollment.roll_no.asc().nulls_last(),
            Student.first_name,
            Student.father_name,
            Enrollment.id,
        )
    )
    students = []
    for e in enrollments:
        mine = records.get(e.id, {})
        students.append(
            RegisterStudent(
                enrollment_id=e.id,
                student_id=e.student_id,
                roll_no=e.roll_no,
                admission_no=e.student.admission_no,
                first_name=e.student.first_name,
                last_name=e.student.last_name,
                father_name=e.student.father_name,
                enrolled_on=e.enrolled_on,
                left_on=e.left_on,
                statuses=[mine.get(day) for day in days],
                totals=status_counts(mine.values()),
                days_taken=len(mine),
                absence_percent_x100=percent_x100(
                    sum(1 for s in mine.values() if s == AttendanceStatus.ABSENT), len(mine)
                ),
            )
        )
    return AttendanceRegister(
        section_id=section.id,
        section_name=section.name,
        grade_level_name=section.grade_level.name,
        academic_year_name=section.academic_year.name,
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
                taken=day in sessions,
            )
            for day in days
        ],
        students=students,
    )


# --- one student's year -----------------------------------------------------------------------


def months_of(year: AcademicYear, calendar: str) -> list[tuple[int, int]]:
    """Every (year, month) of the school calendar that the academic year touches, in order."""
    months: list[tuple[int, int]] = []
    current = period_of(year.start_date, calendar)
    last = period_of(year.end_date, calendar)
    while current <= last:
        months.append(current)
        y, m = current
        current = (y + 1, 1) if m == 12 else (y, m + 1)
    return months


def student_summary(
    db: Session, user: User, student_id: int, year_id: int | None
) -> StudentAttendanceSummary:
    """Counts per status per month of the year (default: current), and the absence
    percentage."""
    if db.get(Student, student_id) is None:
        raise NotFound("Student not found.")
    if is_scoped(user, Permission.ATTENDANCE_MANAGE):
        ensure_student_in_scope(db, user, student_id)
    year = db.get(AcademicYear, year_id) if year_id is not None else get_current_year(db)
    if year is None:
        raise NotFound("Academic year not found.")
    calendar = get_school_settings(db).calendar.value
    enrollment = db.scalars(
        select(Enrollment).where(
            Enrollment.student_id == student_id, Enrollment.academic_year_id == year.id
        )
    ).one_or_none()
    rows = (
        list(
            db.scalars(
                select(StudentAttendance).where(StudentAttendance.enrollment_id == enrollment.id)
            )
        )
        if enrollment
        else []
    )
    by_month: dict[tuple[int, int], list[AttendanceStatus]] = defaultdict(list)
    for row in rows:
        by_month[period_of(row.date, calendar)].append(row.status)
    statuses = [row.status for row in rows]
    return StudentAttendanceSummary(
        student_id=student_id,
        academic_year_id=year.id,
        enrollment_id=enrollment.id if enrollment else None,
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


# --- one day across the school ----------------------------------------------------------------


def _sections_on(db: Session, user: User, day: dt.date) -> Select[Section]:
    year_id = db.scalars(
        select(AcademicYear.id).where(AcademicYear.start_date <= day, AcademicYear.end_date >= day)
    ).first()
    stmt = (
        select(Section)
        .join(Section.grade_level)
        .options(selectinload(Section.grade_level), selectinload(Section.shift))
        .order_by(GradeLevel.level_number, Section.name, Section.id)
    )
    if year_id is None:
        return stmt.where(false())
    stmt = stmt.where(Section.academic_year_id == year_id)
    if is_scoped(user, Permission.ATTENDANCE_MANAGE):
        stmt = stmt.where(Section.id.in_(teacher_section_ids(db, user, year_id)))
    return stmt


def daily_summary(
    db: Session, user: User, day: dt.date, params: PageParams
) -> Page[SectionDaySummary]:
    """Every section of the year that `day` falls in (a teacher's own only), by grade and
    name: whether attendance was taken, by whom, how many are on the roll, and the totals."""
    page = paginate(db, _sections_on(db, user, day), params)
    ids = [s.id for s in page.items]
    sessions = {
        s.section_id: s
        for s in db.scalars(
            select(AttendanceSession)
            .where(AttendanceSession.section_id.in_(ids), AttendanceSession.date == day)
            .options(selectinload(AttendanceSession.taker))
        )
    }
    counts: dict[int, Counter[AttendanceStatus]] = defaultdict(Counter)
    for section_id, status, count in db.execute(
        select(AttendanceSession.section_id, StudentAttendance.status, func.count())
        .join(StudentAttendance.session)
        .where(AttendanceSession.section_id.in_(ids), AttendanceSession.date == day)
        .group_by(AttendanceSession.section_id, StudentAttendance.status)
    ):
        counts[section_id][status] = count
    on_roll: dict[int, int] = {
        section_id: count
        for section_id, count in db.execute(
            select(Enrollment.section_id, func.count())
            .where(
                Enrollment.section_id.in_(ids),
                Enrollment.enrolled_on <= day,
                or_(Enrollment.left_on.is_(None), Enrollment.left_on > day),
            )
            .group_by(Enrollment.section_id)
        )
    }

    def summary(section: Section) -> SectionDaySummary:
        session = sessions.get(section.id)
        return SectionDaySummary(
            section_id=section.id,
            section_name=section.name,
            grade_level_name=section.grade_level.name,
            shift_name=section.shift.name if section.shift else None,
            taken=session is not None,
            taken_by=session.taker.full_name if session else None,
            on_roll=on_roll.get(section.id, 0),
            counts=status_counts(counts[section.id].elements()),
        )

    return page.map(summary)
