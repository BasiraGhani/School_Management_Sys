"""Grade levels, shifts and sections (FR-ACA-3…5)."""

from datetime import datetime, time
from typing import Annotated

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationInfo,
    field_validator,
)
from pydantic_core import PydanticCustomError

from app.modules.classes.models import SectionGender

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
LevelNumber = Annotated[int, Field(ge=1, le=20)]
Capacity = Annotated[int, Field(ge=1, le=500)]


def _blank_to_none(value: object) -> object:
    return None if isinstance(value, str) and not value.strip() else value


Room = Annotated[
    Annotated[str, StringConstraints(strip_whitespace=True, max_length=50)] | None,
    BeforeValidator(_blank_to_none),
]


def end_after_start(end: time | None, info: ValidationInfo) -> time | None:
    start = info.data.get("start_time")
    if start is not None and end is not None and end <= start:
        raise PydanticCustomError("end_before_start", "The end time must be after the start time.")
    return end


# --- grade levels -----------------------------------------------------------------------------


class GradeLevelCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name = Field(examples=["Grade 7"])
    level_number: LevelNumber


class GradeLevelUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name | None = None
    level_number: LevelNumber | None = None


class GradeLevelRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    level_number: int


# --- shifts -----------------------------------------------------------------------------------


class ShiftCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name = Field(examples=["Morning"])
    start_time: time | None = Field(None, examples=["07:30"])
    end_time: time | None = Field(None, examples=["12:00"])

    _end_after_start = field_validator("end_time")(end_after_start)


class ShiftUpdate(BaseModel):
    """PATCH: omitted fields are unchanged; `null` clears a time."""

    model_config = ConfigDict(extra="forbid")

    name: Name | None = None
    start_time: time | None = None
    end_time: time | None = None


class ShiftRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    start_time: time | None
    end_time: time | None


# --- sections ---------------------------------------------------------------------------------


class SectionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    academic_year_id: int = Field(ge=1)
    grade_level_id: int = Field(ge=1)
    name: Name = Field(examples=["A"])
    shift_id: int | None = Field(None, ge=1)
    gender: SectionGender
    capacity: Capacity | None = None
    room: Room = None


class SectionUpdate(BaseModel):
    """PATCH: omitted fields are unchanged; `null` clears shift, capacity or room. A section
    stays in the academic year it was created in."""

    model_config = ConfigDict(extra="forbid")

    grade_level_id: int | None = Field(None, ge=1)
    name: Name | None = None
    shift_id: int | None = Field(None, ge=1)
    gender: SectionGender | None = None
    capacity: Capacity | None = None
    room: Room = None


class SectionRead(BaseModel):
    id: int
    academic_year_id: int
    academic_year_name: str
    grade_level_id: int
    grade_level_name: str
    grade_level_number: int
    name: str
    shift_id: int | None
    shift_name: str | None
    gender: SectionGender
    capacity: int | None
    room: str | None
    enrolled_count: int = Field(description="Students actively enrolled.")
    class_teacher_id: int | None = None
    class_teacher_name: str | None = None
    created_at: datetime
    updated_at: datetime
