"""Students and guardians (FR-STU-1…4, FR-I18N-4).

Persian and Arabic digits are stored as Latin digits in the numbers people search by:
admission number, phones and tazkira numbers. Optional text left blank is stored as null.
"""

import datetime as dt
from collections.abc import Sequence
from datetime import date, datetime
from typing import Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)
from pydantic_core import PydanticCustomError

from app.core.fields import (
    IdNumber,
    Opt100,
    Opt200,
    OptLong,
    OptPhone,
    PastDate,
    PhoneText,
    RunningNo,
    Text100,
    Text150,
    Text500,
)
from app.modules.enrollments.models import EnrollmentStatus
from app.modules.students.models import GuardianRelation, StudentGender, StudentStatus

MAX_GUARDIANS = 10


AdmissionNo = RunningNo
BirthDate = PastDate


# --- guardians --------------------------------------------------------------------------------


class GuardianCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: Text150
    phone: PhoneText = Field(examples=["0700 123 456"])
    phone_alt: OptPhone = None
    occupation: Opt100 = None
    address: OptLong = None
    tazkira_no: IdNumber = None


class GuardianLinkCreate(BaseModel):
    """Link a guardian to a student: an existing one (`guardian_id`) or a new one (`guardian`).
    The first guardian of a student is primary whatever `is_primary` says."""

    model_config = ConfigDict(extra="forbid")

    guardian_id: int | None = Field(None, ge=1)
    guardian: GuardianCreate | None = None
    relation: GuardianRelation
    is_primary: bool = False

    @model_validator(mode="after")
    def _one_guardian(self) -> Self:
        if (self.guardian_id is None) == (self.guardian is None):
            raise PydanticCustomError(
                "guardian_required", "Give either guardian_id or guardian, not both."
            )
        return self


class GuardianLinkUpdate(BaseModel):
    """PATCH a student's guardian: the link (relation, primary) and the guardian's details.
    The details are shared by every student the guardian is linked to."""

    model_config = ConfigDict(extra="forbid")

    relation: GuardianRelation | None = None
    is_primary: bool | None = Field(
        None, description="Only `true`: make another guardian primary to change the primary."
    )
    full_name: Text150 | None = None
    phone: PhoneText | None = None
    phone_alt: OptPhone = None
    occupation: Opt100 = None
    address: OptLong = None
    tazkira_no: IdNumber = None


class GuardianContact(BaseModel):
    """A guardian's name and phones, as a teacher sees them (ARCHITECTURE.md §4.3)."""

    guardian_id: int
    full_name: str
    phone: str
    phone_alt: str | None
    relation: GuardianRelation
    is_primary: bool


class StudentGuardianRead(GuardianContact):
    """A guardian as linked to one student."""

    occupation: str | None
    address: str | None
    tazkira_no: str | None


class StudentBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    admission_no: str
    first_name: str
    last_name: str | None
    father_name: str
    status: StudentStatus


class GuardianRead(BaseModel):
    """A guardian found by phone, with the students already linked (to recognise them)."""

    id: int
    full_name: str
    phone: str
    phone_alt: str | None
    occupation: str | None
    students: list[StudentBrief]


# --- students ---------------------------------------------------------------------------------


class _StudentFields(BaseModel):
    model_config = ConfigDict(extra="forbid")

    first_name: Text100
    last_name: Opt100 = None
    father_name: Text100
    grandfather_name: Opt100 = None
    name_en: Opt200 = None
    gender: StudentGender
    date_of_birth: BirthDate = None
    place_of_birth: Opt100 = None
    tazkira_no: IdNumber = None
    phone: OptPhone = None
    province: Opt100 = None
    district: Opt100 = None
    address: OptLong = None
    previous_school: Opt200 = None
    admission_date: date
    notes: OptLong = None


class StudentCreate(_StudentFields):
    admission_no: AdmissionNo | None = Field(
        None, description="Leave out to get the next number in the school's format."
    )
    guardians: list[GuardianLinkCreate] = Field(default_factory=list, max_length=MAX_GUARDIANS)


class StudentUpdate(BaseModel):
    """PATCH: omitted fields are unchanged. Status changes go through `POST …/status`."""

    model_config = ConfigDict(extra="forbid")

    admission_no: AdmissionNo | None = None
    first_name: Text100 | None = None
    last_name: Opt100 = None
    father_name: Text100 | None = None
    grandfather_name: Opt100 = None
    name_en: Opt200 = None
    gender: StudentGender | None = None
    date_of_birth: BirthDate = None
    place_of_birth: Opt100 = None
    tazkira_no: IdNumber = None
    phone: OptPhone = None
    province: Opt100 = None
    district: Opt100 = None
    address: OptLong = None
    previous_school: Opt200 = None
    admission_date: date | None = None
    notes: OptLong = None


class StatusChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: StudentStatus
    date: dt.date
    reason: Text500


class EnrollmentSummary(BaseModel):
    """The student's enrollment in the current academic year."""

    id: int
    academic_year_id: int
    academic_year_name: str
    section_id: int
    section_name: str
    grade_level_id: int
    grade_level_name: str
    roll_no: int | None
    status: EnrollmentStatus


class StudentListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    admission_no: str
    first_name: str
    last_name: str | None
    father_name: str
    gender: StudentGender
    date_of_birth: date | None
    phone: str | None
    status: StudentStatus
    current_enrollment: EnrollmentSummary | None = None
    photo_url: str | None = None


class StudentTeacherRead(BaseModel):
    """A student as a teacher sees one of their own students: no tazkira numbers (the
    student's or the guardians'); documents are not available to them at all."""

    id: int
    admission_no: str
    first_name: str
    last_name: str | None
    father_name: str
    grandfather_name: str | None
    name_en: str | None
    gender: StudentGender
    date_of_birth: date | None
    place_of_birth: str | None
    phone: str | None
    province: str | None
    district: str | None
    address: str | None
    previous_school: str | None
    admission_date: date
    status: StudentStatus
    status_date: date | None
    status_reason: str | None
    notes: str | None
    guardians: Sequence[GuardianContact]
    current_enrollment: EnrollmentSummary | None
    photo_url: str | None
    created_at: datetime
    updated_at: datetime


class StudentRead(StudentTeacherRead):
    """A student with everything, for users with `students:read`."""

    tazkira_no: str | None
    guardians: Sequence[StudentGuardianRead]
