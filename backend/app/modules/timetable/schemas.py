"""Periods and timetables (FR-TCH-3…5)."""

from datetime import time
from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationInfo,
    field_validator,
)
from pydantic_core import PydanticCustomError

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
Day = Annotated[int, Field(ge=0, le=6, description="0 = Saturday … 6 = Friday")]


def _end_after_start(end: time | None, info: ValidationInfo) -> time | None:
    start = info.data.get("start_time")
    if start is not None and end is not None and end <= start:
        raise PydanticCustomError("end_before_start", "The end time must be after the start time.")
    return end


class PeriodCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    shift_id: int | None = Field(None, ge=1, description="null: periods for every shift")
    name: Name = Field(examples=["Period 1"])
    sort_order: int | None = Field(None, ge=0, le=100, description="Default: after the last.")
    start_time: time
    end_time: time
    is_break: bool = False

    _end = field_validator("end_time")(_end_after_start)


class PeriodUpdate(BaseModel):
    """PATCH: omitted fields are unchanged. A period stays in its shift."""

    model_config = ConfigDict(extra="forbid")

    name: Name | None = None
    sort_order: int | None = Field(None, ge=0, le=100)
    start_time: time | None = None
    end_time: time | None = None
    is_break: bool | None = None


class PeriodRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    shift_id: int | None
    name: str
    sort_order: int
    start_time: time
    end_time: time
    is_break: bool


class EntryItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    day_of_week: Day
    period_id: int = Field(ge=1)
    subject_id: int = Field(ge=1)


class EntryRead(BaseModel):
    """A timetable cell: where, when, what and who."""

    day_of_week: int
    period_id: int
    period_name: str
    start_time: time
    end_time: time
    section_id: int
    section_name: str
    grade_level_name: str
    subject_id: int
    subject_code: str
    subject_name: str
    staff_id: int
    staff_name: str
