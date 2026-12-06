"""Payments and receipts (FR-PAY-1…3)."""

import datetime as dt
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from app.core.fields import Opt100, Text500, not_in_future
from app.modules.payments.models import PaymentMethod, PaymentStatus

Amount = Annotated[int, Field(ge=1, le=1_000_000_000)]


class AllocationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    invoice_id: int = Field(ge=1)
    amount: Amount


class PaymentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    student_id: int = Field(ge=1)
    amount: Amount
    paid_on: Annotated[dt.date, AfterValidator(not_in_future)]
    method: PaymentMethod
    reference: Opt100 = None
    note: Annotated[str | None, Field(max_length=255)] = None
    allocations: list[AllocationIn] | None = Field(
        None,
        max_length=100,
        description="How much goes to each invoice. Default: oldest due date first.",
    )


class PaymentVoid(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: Text500


class AllocationRead(BaseModel):
    invoice_id: int
    invoice_no: str
    period_year: int | None
    period_month: int | None
    description: str = Field(description="The invoice's line descriptions, comma-separated.")
    amount: int


class PaymentSummary(BaseModel):
    id: int
    receipt_no: str
    student_id: int
    student_name: str
    admission_no: str
    paid_on: dt.date
    amount: int
    method: PaymentMethod
    reference: str | None
    received_by: str
    status: PaymentStatus


class SchoolHeader(BaseModel):
    school_name: str
    address: str
    phone: str
    document_header: str
    receipt_footer: str
    currency_code: str
    currency_symbol: str


class PaymentRead(PaymentSummary):
    """Everything a receipt shows."""

    note: str | None
    father_name: str | None
    section_name: str | None = Field(description='The class paid for, as "Grade 7 A".')
    allocations: list[AllocationRead]
    balance_after: int = Field(
        description="What the student still owed once this payment was taken: invoices issued "
        "by then, less valid payments up to this one."
    )
    school: SchoolHeader
    created_at: dt.datetime
    void_reason: str | None
    voided_by: str | None
    voided_at: dt.datetime | None
