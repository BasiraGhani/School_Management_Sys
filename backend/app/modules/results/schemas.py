"""Annual results (FR-RES-1…3, FR-RES-7)."""

import datetime as dt
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.modules.results.engine import Outcome
from app.modules.results.models import FinalOutcome

Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class SubjectResultRead(BaseModel):
    subject_id: int
    subject_code: str
    subject_name: str
    midterm_marks: int | None
    final_marks: int | None
    retake_marks: int | None
    subject_total: int
    passed: bool
    midterm_absent: bool
    final_absent: bool


class ResultRead(BaseModel):
    enrollment_id: int
    student_id: int
    roll_no: int | None
    admission_no: str
    first_name: str
    last_name: str | None
    father_name: str
    total: int
    max_total: int
    percentage_x100: int
    absence_percent_x100: int
    failed_subjects: int
    outcome: Outcome
    rank: int | None
    final_outcome: FinalOutcome | None
    override_reason: str | None
    overridden_by: str | None
    computed_at: dt.datetime
    finalized_at: dt.datetime | None
    subjects: list[SubjectResultRead]


class SectionResults(BaseModel):
    """A section's stored results, by rank (unranked last), then roll number and name."""

    section_id: int
    section_name: str
    grade_level_name: str
    academic_year_name: str
    computed_at: dt.datetime | None
    finalized_at: dt.datetime | None
    results: list[ResultRead]


class NotLockedSheet(BaseModel):
    """A sheet compute needs that is missing or not locked (in 409 `sheets_not_locked`)."""

    exam_kind: str
    subject_id: int
    subject_code: str
    mark_sheet_id: int | None
    status: str = Field(description="draft, submitted, or missing")


class ResultOverride(BaseModel):
    model_config = ConfigDict(extra="forbid")

    outcome: Outcome
    reason: Reason


class ResultsReopen(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: Reason | None = None
