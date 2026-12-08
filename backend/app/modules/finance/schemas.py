"""Student ledger, outstanding balances and defaulters (FR-PAY-4, FR-PAY-5)."""

import datetime as dt
from typing import Literal

from pydantic import BaseModel, Field


class LedgerEntry(BaseModel):
    kind: Literal["invoice", "payment"]
    id: int
    date: dt.date = Field(description="Issue date of an invoice; payment date of a payment.")
    number: str = Field(description="Invoice or receipt number.")
    period_year: int | None = None
    period_month: int | None = None
    due_date: dt.date | None = None
    method: str | None = None
    debit: int = Field(description="An invoice's total.")
    credit: int = Field(description="A payment's amount.")
    balance: int = Field(description="Running balance after this entry; void entries leave it.")
    void: bool


class LedgerTotals(BaseModel):
    billed: int
    paid: int
    balance: int


class Ledger(BaseModel):
    student_id: int
    student_name: str
    admission_no: str
    entries: list[LedgerEntry]
    totals: LedgerTotals


class OutstandingRow(BaseModel):
    id: int = Field(description="The section or grade level.")
    name: str
    billed: int
    paid: int
    outstanding: int


class Outstanding(BaseModel):
    group_by: Literal["section", "grade"]
    rows: list[OutstandingRow]
    totals: LedgerTotals


class Defaulter(BaseModel):
    student_id: int
    student_name: str
    admission_no: str
    section_name: str = Field(description="Class of the most recent overdue invoice.")
    overdue_balance: int
    invoices: int = Field(description="Number of overdue invoices.")
    oldest_due_date: dt.date
    days_overdue: int = Field(description="Days since the oldest due date.")
    guardian_name: str | None = Field(description="The primary guardian.")
    guardian_phone: str | None


class Defaulters(BaseModel):
    as_of: dt.date
    days_overdue: int
    rows: list[Defaulter]
    total: int


class FamilyMember(BaseModel):
    student_id: int
    student_name: str
    admission_no: str
    section_name: str | None = Field(description="Current class, if enrolled.")
    billed: int
    paid: int
    balance: int
    overdue: int = Field(description="Part of the balance past its due date.")


class FamilySummary(BaseModel):
    guardian_id: int
    guardian_name: str
    phone: str
    students: list[FamilyMember]
    totals: LedgerTotals


# --- reports (P7-10) --------------------------------------------------------------------------


class CollectionRow(BaseModel):
    key: str = Field(description="The date, method, cashier's user id or fee type id.")
    label: str
    payments: int = Field(description="Valid payments that count towards this row.")
    amount: int


class Collections(BaseModel):
    date_from: dt.date
    date_to: dt.date
    group_by: Literal["day", "method", "cashier", "fee_type"]
    rows: list[CollectionRow]
    payments: int
    total: int


class ReportCategory(BaseModel):
    id: int
    name: str


class CategoryAmount(BaseModel):
    category_id: int
    amount: int


class IncomeExpenseMonth(BaseModel):
    month: int
    first_day: dt.date
    last_day: dt.date
    income: int = Field(description="Valid payments received in the month.")
    expenses: list[CategoryAmount] = Field(description="Valid expenses, by category.")
    payroll: int = Field(description="Net of the payroll runs paid in the month.")
    expense_total: int
    net: int


class IncomeExpenseTotals(BaseModel):
    income: int
    expenses: list[CategoryAmount]
    payroll: int
    expense_total: int
    net: int


class IncomeExpense(BaseModel):
    year: int = Field(description="In the school's calendar.")
    categories: list[ReportCategory] = Field(description="Categories with an expense that year.")
    months: list[IncomeExpenseMonth]
    totals: IncomeExpenseTotals
