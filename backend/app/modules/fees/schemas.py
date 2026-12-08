"""Fee types, fee plans and discounts (FR-FEE-1…3)."""

import datetime as dt
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.modules.fees.models import DiscountKind, FeeFrequency

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Code = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, to_upper=True, min_length=1, max_length=30, pattern=r"^[\w-]+$"
    ),
]
Money = Annotated[
    int, Field(ge=0, le=1_000_000_000, description="Whole amount in the school's currency.")
]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]


class FeeTypeCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name
    code: Code = Field(examples=["TUITION"])
    frequency: FeeFrequency


class FeeTypeUpdate(BaseModel):
    """PATCH: omitted fields are unchanged. Deactivate a fee type that is in use."""

    model_config = ConfigDict(extra="forbid")

    name: Name | None = None
    code: Code | None = None
    frequency: FeeFrequency | None = None
    is_active: bool | None = None


class FeeTypeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    code: str
    frequency: FeeFrequency
    is_active: bool


class PlanGrade(BaseModel):
    id: int
    name: str
    level_number: int


class PlanCell(BaseModel):
    grade_level_id: int
    fee_type_id: int
    amount: int


class FeePlanMatrix(BaseModel):
    """A year's fee plan: grades down, fee types across, an amount where one is set."""

    academic_year_id: int
    grades: list[PlanGrade]
    fee_types: list[FeeTypeRead]
    cells: list[PlanCell]


class PlanCellIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    grade_level_id: int = Field(ge=1)
    fee_type_id: int = Field(ge=1)
    amount: Money | None = Field(description="null removes the cell.")


class FeePlanSave(BaseModel):
    model_config = ConfigDict(extra="forbid")

    academic_year_id: int = Field(ge=1)
    cells: list[PlanCellIn] = Field(max_length=2000)


class FeePlanCopy(BaseModel):
    model_config = ConfigDict(extra="forbid")

    from_year_id: int = Field(ge=1)
    to_year_id: int = Field(ge=1)


class FeePlanCopyResult(BaseModel):
    copied: int
    skipped: int = Field(description="Cells the target year already had.")


class DiscountCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fee_type_id: int | None = Field(None, ge=1, description="null: every fee type.")
    kind: DiscountKind
    value: int = Field(description="1 to 100 for percent; a positive amount for fixed.")
    reason: Reason
    valid_from: dt.date | None = None
    valid_to: dt.date | None = None


class DiscountUpdate(BaseModel):
    """PATCH: omitted fields are unchanged; the user making the change becomes the approver."""

    model_config = ConfigDict(extra="forbid")

    fee_type_id: int | None = Field(None, ge=1)
    kind: DiscountKind | None = None
    value: int | None = None
    reason: Reason | None = None
    valid_from: dt.date | None = None
    valid_to: dt.date | None = None
    is_active: bool | None = None


class DiscountRead(BaseModel):
    id: int
    enrollment_id: int
    fee_type_id: int | None
    fee_type_name: str | None
    kind: DiscountKind
    value: int
    reason: str
    approved_by: str
    valid_from: dt.date | None
    valid_to: dt.date | None
    is_active: bool
    created_at: dt.datetime
    updated_at: dt.datetime
