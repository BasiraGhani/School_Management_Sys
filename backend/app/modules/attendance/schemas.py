"""Daily student attendance (FR-ATT-1, FR-ATT-2)."""

import datetime as dt
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from app.core.fields import Blank, not_in_future
from app.modules.attendance.models import AttendanceStatus
from app.modules.students.models import StudentGender

Note = Annotated[
    Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)] | None,
    Blank,
]


class AttendanceRecordIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enrollment_id: int = Field(ge=1)
    status: AttendanceStatus
    note: Note = None


class AttendanceSave(BaseModel):
    """`PUT /sections/{id}/attendance`: the whole day for the section, one record for every
    student enrolled in it on that date."""

    model_config = ConfigDict(extra="forbid")

    date: Annotated[dt.date, AfterValidator(not_in_future)]
    records: list[AttendanceRecordIn] = Field(max_length=1000)
    force: bool = Field(
        False, description="Take attendance on a weekly day off (needs `attendance:manage`)."
    )


class AttendanceRow(BaseModel):
    """A student of the section on that date, with their status if attendance was taken."""

    enrollment_id: int
    student_id: int
    roll_no: int | None
    admission_no: str
    first_name: str
    last_name: str | None
    father_name: str
    gender: StudentGender
    status: AttendanceStatus | None
    note: str | None


class AttendanceDay(BaseModel):
    section_id: int
    date: dt.date
    taken: bool
    taken_by: str | None = Field(description="Full name of whoever saved it last.")
    taken_at: dt.datetime | None
    is_day_off: bool
    students: list[AttendanceRow]
