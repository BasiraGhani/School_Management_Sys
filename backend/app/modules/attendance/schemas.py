"""Daily student attendance (FR-ATT-1, FR-ATT-2)."""

import datetime as dt
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from app.core.fields import Blank, not_in_future
from app.modules.attendance.models import AttendanceStatus
from app.modules.staff.models import StaffStatus, StaffType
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


# --- registers and summaries (P5-02) ----------------------------------------------------------


class StatusCounts(BaseModel):
    present: int = 0
    absent: int = 0
    late: int = 0
    sick: int = 0
    leave: int = 0


class RegisterDay(BaseModel):
    date: dt.date
    day: int = Field(description="Day of the month in the school's calendar.")
    weekday: int = Field(description="0 = Saturday … 6 = Friday")
    is_day_off: bool
    taken: bool


class RegisterStudent(BaseModel):
    enrollment_id: int
    student_id: int
    roll_no: int | None
    admission_no: str
    first_name: str
    last_name: str | None
    father_name: str
    enrolled_on: dt.date
    left_on: dt.date | None
    statuses: list[AttendanceStatus | None] = Field(
        description="One per day of `days`: null when not taken or not enrolled that day."
    )
    totals: StatusCounts
    days_taken: int
    absence_percent_x100: int = Field(description="Absent days ÷ days taken, in hundredths.")


class AttendanceRegister(BaseModel):
    """A month of a section's attendance in the school's calendar (FR-ATT-3)."""

    section_id: int
    section_name: str
    grade_level_name: str
    academic_year_name: str
    calendar: str
    year: int
    month: int
    start_date: dt.date
    end_date: dt.date
    days: list[RegisterDay]
    students: list[RegisterStudent]


class MonthSummary(StatusCounts):
    year: int
    month: int
    days_taken: int


class StudentAttendanceSummary(BaseModel):
    """A student's attendance in one academic year (FR-ATT-4)."""

    student_id: int
    academic_year_id: int
    enrollment_id: int | None = Field(description="null: not enrolled that year.")
    calendar: str
    months: list[MonthSummary]
    totals: StatusCounts
    days_taken: int
    absence_percent_x100: int


class SectionDaySummary(BaseModel):
    """One section on one day: taken or not, with totals (FR-ATT-5)."""

    section_id: int
    section_name: str
    grade_level_name: str
    shift_name: str | None
    taken: bool
    taken_by: str | None
    on_roll: int
    counts: StatusCounts


# --- staff attendance (P5-03) -----------------------------------------------------------------


class StaffRecordIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    staff_id: int = Field(ge=1)
    status: AttendanceStatus
    note: Note = None


class StaffAttendanceSave(BaseModel):
    """`PUT /staff-attendance`: one record for every active staff member; staff on leave may
    be included."""

    model_config = ConfigDict(extra="forbid")

    date: Annotated[dt.date, AfterValidator(not_in_future)]
    records: list[StaffRecordIn] = Field(max_length=2000)


class StaffAttendanceRow(BaseModel):
    staff_id: int
    staff_no: str
    first_name: str
    last_name: str | None
    staff_type: StaffType
    staff_status: StaffStatus
    expected: bool = Field(description="Must be in a submission for this date.")
    status: AttendanceStatus | None
    note: str | None


class StaffAttendanceDay(BaseModel):
    date: dt.date
    taken: bool
    marked_by: str | None = Field(description="Full name of whoever saved it last.")
    is_day_off: bool
    staff: list[StaffAttendanceRow]


class StaffRegisterRow(BaseModel):
    staff_id: int
    staff_no: str
    first_name: str
    last_name: str | None
    staff_type: StaffType
    statuses: list[AttendanceStatus | None] = Field(description="One per day of `days`.")
    totals: StatusCounts
    days_taken: int
    absence_percent_x100: int


class StaffRegister(BaseModel):
    calendar: str
    year: int
    month: int
    start_date: dt.date
    end_date: dt.date
    days: list[RegisterDay]
    staff: list[StaffRegisterRow]


class StaffAttendanceSummary(BaseModel):
    """A staff member's attendance in one academic year, month by month."""

    staff_id: int
    academic_year_id: int
    calendar: str
    months: list[MonthSummary]
    totals: StatusCounts
    days_taken: int
    absence_percent_x100: int
