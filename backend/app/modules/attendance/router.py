"""/sections/{id}/attendance: one section's daily attendance (FR-ATT-1, FR-ATT-2).

Read: `attendance:read`; save: `attendance:mark`. Teachers are limited to their own sections
and to the edit window; `attendance:manage` reaches every section and date of an open year.
"""

import datetime as dt
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query

from app.core.db import DbSession
from app.core.permissions import Permission, require
from app.modules.attendance import service
from app.modules.attendance.schemas import AttendanceDay, AttendanceSave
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
