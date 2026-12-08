"""Promotion and year rollover (FR-PRO-1…4)."""

from pydantic import BaseModel, ConfigDict, Field

from app.modules.promotion.rules import Action, Reason


class CopyStructure(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_year_id: int = Field(ge=1)
    include_assignments: bool = Field(
        False, description="Also copy class teachers and teaching assignments."
    )


class CopyResult(BaseModel):
    created: list[str] = Field(description="Sections created, as 'Grade Section'.")
    skipped: int = Field(description="Sections that already existed in the target year.")
    class_teachers: int
    assignments: int


class RolloverRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_year_id: int = Field(ge=1)


class PreviewStudent(BaseModel):
    enrollment_id: int
    student_id: int
    name: str
    roll_no: int | None
    outcome: str | None = Field(description="Effective: after the retake when there is one.")
    action: Action
    reason: Reason | str | None = Field(
        description="no_result, unresolved, already_enrolled or already_graduated"
    )
    target_section_id: int | None


class PreviewSection(BaseModel):
    section_id: int
    section_name: str
    grade_level_name: str
    finalized: bool
    has_results: bool
    last_grade: bool
    promote_section_id: int | None = Field(description="Suggested section of the next grade.")
    retain_section_id: int | None = Field(description="Suggested section of the same grade.")
    students: list[PreviewStudent]


class RolloverPreview(BaseModel):
    source_year_id: int
    target_year_id: int
    sections: list[PreviewSection]


class SectionPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    section_id: int = Field(ge=1)
    promote_section_id: int | None = Field(None, ge=1)
    retain_section_id: int | None = Field(None, ge=1)
    allow_unfinalised: bool = Field(
        False, description="Move students although the results are not final (audited)."
    )


class StudentOverride(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enrollment_id: int = Field(ge=1)
    action: Action
    target_section_id: int | None = Field(None, ge=1)


class RolloverApply(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_year_id: int = Field(ge=1)
    sections: list[SectionPlan] = Field(min_length=1, max_length=500)
    students: list[StudentOverride] = Field(default_factory=list, max_length=5000)


class RolloverStudent(BaseModel):
    enrollment_id: int
    name: str
    reason: str


class RolloverResult(BaseModel):
    promoted: int
    retained: int
    graduated: int
    not_moved: int
    skipped: list[RolloverStudent] = Field(description="Already enrolled or graduated.")
    unresolved: list[RolloverStudent] = Field(description="Conditional, retake not applied.")
