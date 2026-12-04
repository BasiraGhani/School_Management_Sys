"""Mark sheets and marks entry (FR-EXM-2…4)."""

import datetime as dt
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.modules.exams.models import ExamKind, ExamStatus
from app.modules.marks.models import SheetStatus
from app.modules.students.models import StudentGender

Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class SheetSummary(BaseModel):
    """One curriculum subject of a section for an exam."""

    id: int
    subject_id: int
    subject_code: str
    subject_name: str
    status: SheetStatus
    entered: int = Field(description="Active students with a mark or marked absent.")
    total: int = Field(description="Active students in the section.")


class SectionSheets(BaseModel):
    exam_id: int
    section_id: int
    sheets: list[SheetSummary]


class MarkRow(BaseModel):
    enrollment_id: int
    student_id: int
    roll_no: int | None
    admission_no: str
    first_name: str
    last_name: str | None
    father_name: str
    gender: StudentGender
    active: bool = Field(
        description="Still enrolled in the section (others are shown only "
        "because they have a mark here)."
    )
    marks_obtained: int | None
    is_absent: bool


class SheetRead(BaseModel):
    id: int
    exam_id: int
    exam_name: str
    exam_kind: ExamKind
    exam_status: ExamStatus
    max_marks: int
    section_id: int
    section_name: str
    grade_level_name: str
    subject_id: int
    subject_code: str
    subject_name: str
    status: SheetStatus
    submitted_by: str | None
    submitted_at: dt.datetime | None
    locked_by: str | None
    locked_at: dt.datetime | None
    rows: list[MarkRow]


class MarkIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enrollment_id: int = Field(ge=1)
    marks_obtained: int | None = Field(None, description="null clears the mark.")
    is_absent: bool = False


class SheetLock(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: Reason | None = None


class SheetUnlock(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: Reason
