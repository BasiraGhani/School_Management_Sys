"""Exams (FR-EXM-1)."""

import datetime as dt
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.modules.exams.models import ExamKind, ExamStatus

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
MaxMarks = Annotated[int, Field(ge=1, le=1000)]


class ExamCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    academic_year_id: int = Field(ge=1)
    term_id: int | None = Field(None, ge=1)
    name: Name
    kind: ExamKind
    max_marks: MaxMarks | None = Field(
        None,
        description="Default from settings: midterm_max, final_max, or both added for a retake.",
    )
    start_date: dt.date | None = None
    end_date: dt.date | None = None


class ExamUpdate(BaseModel):
    """PATCH: omitted fields are unchanged. The year and kind are fixed; status changes go
    through `POST …/open`, `/close` and `/reopen`."""

    model_config = ConfigDict(extra="forbid")

    term_id: int | None = Field(None, ge=1)
    name: Name | None = None
    max_marks: MaxMarks | None = None
    start_date: dt.date | None = None
    end_date: dt.date | None = None


class ExamReopen(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class ExamRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    academic_year_id: int
    academic_year_name: str
    term_id: int | None
    term_name: str | None
    name: str
    kind: ExamKind
    max_marks: int
    start_date: dt.date | None
    end_date: dt.date | None
    status: ExamStatus
    created_at: dt.datetime
    updated_at: dt.datetime
