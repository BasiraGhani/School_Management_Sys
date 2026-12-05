"""Invoices (FR-FEE-4…6)."""

import datetime as dt
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.modules.invoices.models import InvoiceStatus

Money = Annotated[int, Field(ge=0, le=1_000_000_000)]
Month = Annotated[int, Field(ge=1, le=12)]
Year = Annotated[int, Field(ge=1, le=9999, description="In the school's calendar.")]


class Generate(BaseModel):
    """One invoice per enrollment in scope for a month (ARCHITECTURE.md §11)."""

    model_config = ConfigDict(extra="forbid")

    period_year: Year
    period_month: Month
    scope: Literal["all", "grade", "section", "enrollment"] = "all"
    scope_id: int | None = Field(
        None, ge=1, description="The grade level, section or enrollment; none for all."
    )
    due_date: dt.date
    dry_run: bool = False


class Problem(BaseModel):
    enrollment_id: int
    student_id: int
    name: str
    code: str = Field(description="no_fee_plan")


class GenerateResult(BaseModel):
    created: int
    skipped: int = Field(description="Already invoiced for the period.")
    total: int = Field(description="Sum of the invoices created (or that would be, in a dry run).")
    problems: list[Problem]
    dry_run: bool


class Period(BaseModel):
    model_config = ConfigDict(extra="forbid")

    year: Year
    month: Month


class GenerateAhead(BaseModel):
    """Invoices for future months of one student, to pay in advance."""

    model_config = ConfigDict(extra="forbid")

    enrollment_id: int = Field(ge=1)
    periods: list[Period] = Field(min_length=1, max_length=24)
    due_dates: list[dt.date] = Field(min_length=1, max_length=24, description="One per period.")


class ManualLine(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fee_type_id: int = Field(ge=1)
    amount: Money | None = Field(None, description="Default: the fee plan's amount.")
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=255)] | None = (
        None
    )


class ManualInvoice(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enrollment_id: int = Field(ge=1)
    lines: list[ManualLine] = Field(min_length=1, max_length=50)
    due_date: dt.date


class InvoiceVoid(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class InvoiceLineRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    fee_type_id: int
    description: str
    amount: int
    discount_amount: int
    net_amount: int


class InvoiceSummary(BaseModel):
    id: int
    invoice_no: str
    student_id: int
    student_name: str
    admission_no: str
    enrollment_id: int
    section_name: str
    period_year: int | None
    period_month: int | None
    issue_date: dt.date
    due_date: dt.date
    total: int
    paid_total: int
    balance: int
    status: InvoiceStatus
    overdue: bool


class InvoiceRead(InvoiceSummary):
    subtotal: int
    discount_total: int
    lines: list[InvoiceLineRead]
    created_by: str
    void_reason: str | None
    voided_by: str | None
    voided_at: dt.datetime | None
