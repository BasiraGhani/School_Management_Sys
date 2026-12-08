"""Expense categories and expenses (FR-EXP-1…3)."""

import datetime as dt
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from app.core.fields import Blank, Text500, not_in_future
from app.modules.expenses.models import ExpenseStatus

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Amount = Annotated[
    int, Field(ge=1, le=1_000_000_000, description="Whole amount in the school's currency.")
]
ExpenseDate = Annotated[dt.date, AfterValidator(not_in_future)]
Payee = Annotated[
    Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)] | None,
    Blank,
]
Reference = Annotated[
    Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)] | None,
    Blank,
]


class CategoryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name


class CategoryUpdate(BaseModel):
    """PATCH: omitted fields are unchanged. Deactivate a category that is in use."""

    model_config = ConfigDict(extra="forbid")

    name: Name | None = None
    is_active: bool | None = None


class CategoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    is_active: bool


class ExpenseCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expense_date: ExpenseDate
    category_id: int = Field(ge=1)
    amount: Amount
    payee: Payee = None
    description: Text500
    reference: Reference = None


class ExpenseUpdate(BaseModel):
    """PATCH, only by its creator on the day it was entered; afterwards void it and enter it
    again."""

    model_config = ConfigDict(extra="forbid")

    expense_date: ExpenseDate | None = None
    category_id: int | None = Field(None, ge=1)
    amount: Amount | None = None
    payee: Payee = None
    description: Text500 | None = None
    reference: Reference = None


class ExpenseVoid(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: Text500


class ExpenseRead(BaseModel):
    id: int
    expense_date: dt.date
    category_id: int
    category_name: str
    amount: int
    payee: str | None
    description: str
    reference: str | None
    status: ExpenseStatus
    created_by: str = Field(description="Full name of who entered it.")
    created_at: dt.datetime
    editable: bool = Field(description="Whether the caller may still edit it (see PATCH).")
    void_reason: str | None
    voided_by: str | None
