"""Students and guardians (FR-STU-1…4, FR-I18N-4).

Persian and Arabic digits are stored as Latin digits in the numbers people search by:
admission number, phones and tazkira numbers. Optional text left blank is stored as null.
"""

import datetime as dt
from datetime import date, datetime
from typing import Annotated, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)
from pydantic_core import PydanticCustomError

from app.core import clock
from app.core.text import normalize_digits
from app.modules.enrollments.models import EnrollmentStatus
from app.modules.students.models import GuardianRelation, StudentGender, StudentStatus

MAX_GUARDIANS = 10


def _blank_to_none(value: object) -> object:
    return None if isinstance(value, str) and not value.strip() else value


def _latin_digits(value: object) -> object:
    return normalize_digits(value) if isinstance(value, str) else value


def _not_in_future(value: date | None) -> date | None:
    if value is not None and value > clock.today():
        raise PydanticCustomError("in_future", "This date is in the future.")
    return value


Blank = BeforeValidator(_blank_to_none)
Digits = BeforeValidator(_latin_digits)

Text100 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Text150 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]
Text200 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Text500 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
LongText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]
Opt100 = Annotated[Text100 | None, Blank]
Opt200 = Annotated[Text200 | None, Blank]
OptLong = Annotated[LongText | None, Blank]

PhoneText = Annotated[
    str,
    Digits,
    StringConstraints(
        strip_whitespace=True, min_length=3, max_length=30, pattern=r"^[0-9+()\- ]+$"
    ),
]
OptPhone = Annotated[PhoneText | None, Blank]
IdNumber = Annotated[
    Annotated[str, Digits, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
    | None,
    Blank,
]
AdmissionNo = Annotated[
    str, Digits, StringConstraints(strip_whitespace=True, min_length=1, max_length=30)
]
BirthDate = Annotated[date | None, AfterValidator(_not_in_future)]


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


class StudentGuardianRead(BaseModel):
    """A guardian as linked to one student."""

    guardian_id: int
    full_name: str
    phone: str
    phone_alt: str | None
    occupation: str | None
    address: str | None
    tazkira_no: str | None
    relation: GuardianRelation
    is_primary: bool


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


class StudentRead(BaseModel):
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
    tazkira_no: str | None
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
    guardians: list[StudentGuardianRead]
    current_enrollment: EnrollmentSummary | None
    photo_url: str | None
    created_at: datetime
    updated_at: datetime
