"""Student attendance: a section's day (FR-ATT-1, FR-ATT-2), its monthly register (FR-ATT-3), a
student's year (FR-ATT-4) and the school's day (FR-ATT-5).

Read: `attendance:read`; save: `attendance:mark`. Teachers are limited to their own sections
and to the edit window; `attendance:manage` reaches every section and date of an open year.
"""

import datetime as dt
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query

from app.core.db import DbSession
from app.core.pagination import Page, Pagination
from app.core.permissions import Permission, require
from app.modules.attendance import reports, service
from app.modules.attendance.schemas import (
    AttendanceDay,
    AttendanceRegister,
    AttendanceSave,
    SectionDaySummary,
    StudentAttendanceSummary,
)
from app.modules.classes.service import get_section
from app.modules.users.models import User

router = APIRouter(tags=["attendance"])

Reader = Annotated[User, Depends(require(Permission.ATTENDANCE_READ))]
Marker = Annotated[User, Depends(require(Permission.ATTENDANCE_MARK))]
SectionId = Annotated[int, Path(ge=1)]


@router.get("/sections/{section_id}/attendance", response_model=AttendanceDay)
def read_attendance(
    section_id: SectionId,
    user: Reader,
    db: DbSession,
    date: Annotated[dt.date, Query(description="The school day (Gregorian ISO date).")],
) -> AttendanceDay:
    """Every student on the section's roll that day, with their status, or `taken: false`."""
    return service.read_day(db, user, get_section(db, section_id), date)


@router.put("/sections/{section_id}/attendance", response_model=AttendanceDay)
def save_attendance(
    section_id: SectionId, body: AttendanceSave, actor: Marker, db: DbSession
) -> AttendanceDay:
    """Create or replace the day: one record for every student on the roll. 422 `missing`
    lists who was left out in `details.missing`."""
    return service.save_day(db, actor=actor, section=get_section(db, section_id), data=body)


@router.get("/sections/{section_id}/attendance/register", response_model=AttendanceRegister)
def attendance_register(
    section_id: SectionId,
    user: Reader,
    db: DbSession,
    year: Annotated[int, Query(ge=1, le=9999, description="In the school's calendar.")],
    month: Annotated[int, Query(ge=1, le=12)],
) -> AttendanceRegister:
    """Every day of the month for each of the section's students, with per-student totals."""
    return reports.register(db, user, get_section(db, section_id), year=year, month=month)


@router.get("/students/{student_id}/attendance/summary", response_model=StudentAttendanceSummary)
def student_attendance_summary(
    student_id: Annotated[int, Path(ge=1)],
    user: Reader,
    db: DbSession,
    academic_year_id: Annotated[
        int | None, Query(ge=1, description="Default: the current year")
    ] = None,
) -> StudentAttendanceSummary:
    """Counts per status for each month of the year, and the absence percentage."""
    return reports.student_summary(db, user, student_id, academic_year_id)


@router.get("/attendance/daily-summary", response_model=Page[SectionDaySummary])
def daily_summary(
    user: Reader,
    db: DbSession,
    params: Pagination,
    date: Annotated[dt.date, Query(description="The school day (Gregorian ISO date).")],
) -> Page[SectionDaySummary]:
    """Every section of that day's academic year, by grade and name: taken or not, with
    totals. Teachers see only their own sections."""
    return reports.daily_summary(db, user, date, params)
