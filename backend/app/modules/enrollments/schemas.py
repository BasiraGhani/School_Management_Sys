"""Enrollment (FR-ENR-1…6)."""

import datetime as dt
from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.modules.enrollments.models import EnrollmentStatus
from app.modules.students.models import StudentGender, StudentStatus

RollNo = Annotated[int, Field(ge=1, le=999)]
MAX_BULK = 200


class EnrollmentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    student_id: int = Field(ge=1)
    section_id: int = Field(ge=1)
    enrolled_on: dt.date | None = Field(None, description="Default: today.")
    roll_no: RollNo | None = Field(None, description="Default: after the last in the section.")
    force: bool = Field(False, description="Enroll even if the section is full (audited).")


class BulkEnroll(BaseModel):
    model_config = ConfigDict(extra="forbid")

    section_id: int = Field(ge=1)
    student_ids: list[Annotated[int, Field(ge=1)]] = Field(min_length=1, max_length=MAX_BULK)
    enrolled_on: dt.date | None = Field(None, description="Default: today.")
    force: bool = False


class EnrollmentUpdate(BaseModel):
    """PATCH: omitted fields are unchanged; `roll_no: null` clears the roll number."""

    model_config = ConfigDict(extra="forbid")

    roll_no: RollNo | None = None
    enrolled_on: dt.date | None = None


class Transfer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    section_id: int = Field(ge=1)
    force: bool = False


class Withdraw(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: dt.date
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class RenumberOrder(StrEnum):
    NAME = "name"
    ADMISSION_NO = "admission_no"


class Renumber(BaseModel):
    model_config = ConfigDict(extra="forbid")

    order_by: RenumberOrder = RenumberOrder.NAME


class EnrollmentRead(BaseModel):
    id: int
    student_id: int
    academic_year_id: int
    academic_year_name: str
    section_id: int
    section_name: str
    grade_level_id: int
    grade_level_name: str
    roll_no: int | None
    enrolled_on: dt.date
    status: EnrollmentStatus
    left_on: dt.date | None
    leave_reason: str | None
    created_at: datetime
    updated_at: datetime


class RosterEntry(BaseModel):
    enrollment_id: int
    roll_no: int | None
    enrolled_on: dt.date
    student_id: int
    admission_no: str
    first_name: str
    last_name: str | None
    father_name: str
    gender: StudentGender
    student_status: StudentStatus


class RenumberResult(BaseModel):
    renumbered: int
