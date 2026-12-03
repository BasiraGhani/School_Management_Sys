"""Subjects and curriculum (FR-ACA-6, FR-ACA-7)."""

from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

SubjectName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
# Letters (any script), digits, "-" and "_"; stored in upper case.
SubjectCode = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=20, pattern=r"^[\w-]+$"),
    AfterValidator(str.upper),
]


class SubjectCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: SubjectName = Field(examples=["Mathematics"])
    code: SubjectCode = Field(examples=["MATH"])


class SubjectUpdate(BaseModel):
    """PATCH: omitted fields are unchanged. Activation has its own endpoints."""

    model_config = ConfigDict(extra="forbid")

    name: SubjectName | None = None
    code: SubjectCode | None = None


class SubjectRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    code: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class CurriculumItem(BaseModel):
    """One subject of a grade, as sent in `PUT /grade-levels/{id}/subjects`."""

    model_config = ConfigDict(extra="forbid")

    subject_id: int = Field(ge=1)
    sort_order: int = Field(ge=0, le=100)
    counts_in_total: bool = True


class CurriculumItemRead(BaseModel):
    subject_id: int
    subject_code: str
    subject_name: str
    subject_is_active: bool
    sort_order: int
    counts_in_total: bool
