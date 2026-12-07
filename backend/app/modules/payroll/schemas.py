"""Salary advances and payroll (FR-PRL-1…3)."""

import datetime as dt
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from app.core.fields import Blank, not_in_future
from app.modules.payments.models import PaymentMethod
from app.modules.payroll.models import PayrollStatus

Money = Annotated[int, Field(ge=0, le=1_000_000_000, description="Whole amount.")]
PastDay = Annotated[dt.date, AfterValidator(not_in_future)]
Note = Annotated[
    Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)] | None,
    Blank,
]


class AdvanceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    advance_date: PastDay
    amount: Annotated[int, Field(ge=1, le=1_000_000_000)]
    note: Note = None


class AdvanceRead(BaseModel):
    id: int
    staff_id: int
    staff_name: str
    staff_no: str
    advance_date: dt.date
    amount: int
    settled_amount: int
    outstanding: int
    note: str | None
    created_by: str


class RunCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    period_year: Annotated[int, Field(ge=1, le=9999, description="In the school's calendar.")]
    period_month: Annotated[int, Field(ge=1, le=12)]


class ItemUpdate(BaseModel):
    """PATCH a draft run's item: omitted fields are unchanged."""

    model_config = ConfigDict(extra="forbid")

    allowances: Money | None = None
    deductions: Money | None = None
    advance_deduction: Money | None = None
    note: Note = None


class RunPay(BaseModel):
    model_config = ConfigDict(extra="forbid")

    paid_on: PastDay
    payment_method: PaymentMethod


class ItemRead(BaseModel):
    id: int
    staff_id: int
    staff_name: str
    staff_no: str
    staff_type: str
    base_salary: int
    allowances: int
    deductions: int
    advance_deduction: int
    net_amount: int
    note: str | None
    advances_outstanding: int = Field(
        description="The staff member's advances not yet settled (before this run, if final)."
    )


class RunTotals(BaseModel):
    staff: int
    base_salary: int
    allowances: int
    deductions: int
    advance_deduction: int
    net_amount: int


class RunSummary(BaseModel):
    id: int
    period_year: int
    period_month: int
    status: PayrollStatus
    finalized_by: str | None
    finalized_at: dt.datetime | None
    paid_on: dt.date | None
    payment_method: PaymentMethod | None
    totals: RunTotals


class RunRead(RunSummary):
    items: list[ItemRead]


class RefreshResult(BaseModel):
    added: int
    removed: int
    run: RunRead
