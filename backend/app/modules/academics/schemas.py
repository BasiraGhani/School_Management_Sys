"""Academic years and terms (FR-ACA-1, FR-ACA-2)."""

from datetime import date, datetime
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

from app.modules.academics.models import YearStatus

YearName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
TermName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


def end_after_start(end: date, info: ValidationInfo) -> date:
    start = info.data.get("start_date")
    if start is not None and end <= start:
        raise PydanticCustomError("end_before_start", "The end date must be after the start date.")
    return end


class YearCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: YearName = Field(examples=["1405"])
    start_date: date
    end_date: date

    _end_after_start = field_validator("end_date")(end_after_start)


class YearUpdate(BaseModel):
    """PATCH: omitted fields are unchanged. The status changes only through set-current,
    close and reopen."""

    model_config = ConfigDict(extra="forbid")

    name: YearName | None = None
    start_date: date | None = None
    end_date: date | None = None


class YearRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    start_date: date
    end_date: date
    is_current: bool
    status: YearStatus
    created_at: datetime
    updated_at: datetime


class TermCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: TermName
    sort_order: int | None = Field(None, ge=0, le=100, description="Default: after the last term.")
    start_date: date
    end_date: date

    _end_after_start = field_validator("end_date")(end_after_start)


class TermUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: TermName | None = None
    sort_order: int | None = Field(None, ge=0, le=100)
    start_date: date | None = None
    end_date: date | None = None


class TermRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    academic_year_id: int
    name: str
    sort_order: int
    start_date: date
    end_date: date
