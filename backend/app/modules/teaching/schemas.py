"""Class teachers and teaching assignments (FR-TCH-1, FR-TCH-2)."""

from pydantic import BaseModel, ConfigDict, Field


class ClassTeacherSet(BaseModel):
    model_config = ConfigDict(extra="forbid")

    staff_id: int | None = Field(None, ge=1, description="null removes the class teacher.")


class AssignmentItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subject_id: int = Field(ge=1)
    staff_id: int = Field(ge=1)


class AssignmentRead(BaseModel):
    subject_id: int
    subject_code: str
    subject_name: str
    staff_id: int
    staff_name: str


class TaughtSubject(BaseModel):
    id: int
    code: str
    name: str


class TaughtSection(BaseModel):
    section_id: int
    section_name: str
    grade_level_id: int
    grade_level_name: str
    is_class_teacher: bool
    subjects: list[TaughtSubject]


class MyTeaching(BaseModel):
    """The signed-in user's classes in a year; empty without a staff record."""

    academic_year_id: int | None
    staff_id: int | None
    sections: list[TaughtSection]
