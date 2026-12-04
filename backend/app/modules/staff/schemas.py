"""Staff (FR-STF-1…4). Salary is only in `StaffReadWithSalary` (FR-STF-3)."""

from datetime import date, datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.core.fields import (
    IdNumber,
    Opt100,
    Opt200,
    OptLong,
    OptPhone,
    PastDate,
    RunningNo,
    Text100,
)
from app.core.languages import Language
from app.core.permissions import Role
from app.modules.staff.models import StaffGender, StaffStatus, StaffType
from app.modules.users.schemas import Email, Username

StaffNo = RunningNo  # Latin digits, 1..30 characters
HireDate = PastDate
Salary = Annotated[
    int, Field(ge=0, le=1_000_000_000, description="Whole amount in the school's currency.")
]


class StaffCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    staff_no: StaffNo | None = Field(None, description="Leave out to get the next number.")
    first_name: Text100
    last_name: Opt100 = None
    father_name: Opt100 = None
    gender: StaffGender
    phone: OptPhone = None
    email: Email | None = None
    address: OptLong = None
    tazkira_no: IdNumber = None
    staff_type: StaffType
    qualification: Opt200 = None
    hire_date: HireDate = None
    base_salary: Salary = Field(0, description="Needs `staff:read_salary` to set.")


class StaffUpdate(BaseModel):
    """PATCH: omitted fields are unchanged. Status changes go through `POST …/status`."""

    model_config = ConfigDict(extra="forbid")

    staff_no: StaffNo | None = None
    first_name: Text100 | None = None
    last_name: Opt100 = None
    father_name: Opt100 = None
    gender: StaffGender | None = None
    phone: OptPhone = None
    email: Email | None = None
    address: OptLong = None
    tazkira_no: IdNumber = None
    staff_type: StaffType | None = None
    qualification: Opt200 = None
    hire_date: HireDate = None
    base_salary: Salary | None = Field(None, description="Needs `staff:read_salary` to set.")


class StaffStatusChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: StaffStatus
    reason: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = None


class LinkedUser(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    is_active: bool


class StaffRead(BaseModel):
    """A staff member without the salary."""

    id: int
    staff_no: str
    first_name: str
    last_name: str | None
    father_name: str | None
    gender: StaffGender
    phone: str | None
    email: str | None
    address: str | None
    tazkira_no: str | None
    staff_type: StaffType
    qualification: str | None
    hire_date: date | None
    status: StaffStatus
    user: LinkedUser | None
    photo_url: str | None
    created_at: datetime
    updated_at: datetime


class StaffReadWithSalary(StaffRead):
    """A staff member with the salary, for users with `staff:read_salary`."""

    base_salary: int


class StaffUserCreate(BaseModel):
    """`POST /staff/{id}/user`: a user account for the staff member. Name, email and phone come
    from the staff record."""

    model_config = ConfigDict(extra="forbid")

    username: Username
    roles: Annotated[list[Role], Field(min_length=1, max_length=len(Role))]
    preferred_language: Language | None = None


class StaffPhoto(BaseModel):
    photo_url: str
