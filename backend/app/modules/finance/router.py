"""Student ledger, outstanding balances, defaulters and the family view (FR-PAY-4, FR-PAY-5).
All need `invoices:read`. Reports return every row (no pages): their screens print and export
the whole list."""

import datetime as dt
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query, Response

from app.core.db import DbSession
from app.core.languages import Language
from app.core.permissions import Permission, require
from app.core.spreadsheet import XLSX, export_filename, xlsx_response
from app.modules.finance import export, reports, service
from app.modules.finance.schemas import (
    Collections,
    Defaulters,
    FamilySummary,
    IncomeExpense,
    Ledger,
    Outstanding,
)
from app.modules.users.models import User

router = APIRouter(tags=["finance"])

Reader = Annotated[User, Depends(require(Permission.INVOICES_READ))]
Reports = Annotated[User, Depends(require(Permission.FINANCE_REPORTS_READ))]
Format = Literal["json", "xlsx"]


@router.get("/students/{student_id}/ledger", response_model=Ledger)
def student_ledger(student_id: Annotated[int, Path(ge=1)], _: Reader, db: DbSession) -> Ledger:
    """Invoices and payments in date order with the running balance; void ones are flagged and
    left out of the balance and totals."""
    return service.ledger(db, student_id)


@router.get("/finance/outstanding", response_model=Outstanding)
def outstanding(
    _: Reader,
    db: DbSession,
    group_by: Literal["section", "grade"] = "section",
    academic_year_id: Annotated[int | None, Query(ge=1)] = None,
) -> Outstanding:
    """Billed, paid and outstanding by the class each invoice was issued for."""
    return service.outstanding(db, group_by, academic_year_id)


@router.get(
    "/finance/outstanding/export", response_class=Response, responses={200: {"content": {XLSX: {}}}}
)
def export_outstanding(
    _: Reader,
    db: DbSession,
    group_by: Literal["section", "grade"] = "section",
    academic_year_id: Annotated[int | None, Query(ge=1)] = None,
    lang: Language | None = None,
) -> Response:
    """The outstanding report as XLSX, with a total row."""
    data = export.outstanding(
        db, group_by=group_by, academic_year_id=academic_year_id, language=lang
    )
    return xlsx_response(data, export_filename("outstanding"))


@router.get("/finance/defaulters", response_model=Defaulters)
def defaulters(
    _: Reader,
    db: DbSession,
    days_overdue: Annotated[int, Query(ge=0, le=3650)] = 0,
    section_id: Annotated[int | None, Query(ge=1)] = None,
    grade_level_id: Annotated[int | None, Query(ge=1)] = None,
) -> Defaulters:
    """Students with an unpaid or part-paid invoice more than `days_overdue` days past its due
    date, the longest overdue first, with their primary guardian's phone."""
    return service.defaulters(
        db, days_overdue=days_overdue, section_id=section_id, grade_level_id=grade_level_id
    )


@router.get(
    "/finance/defaulters/export", response_class=Response, responses={200: {"content": {XLSX: {}}}}
)
def export_defaulters(
    _: Reader,
    db: DbSession,
    days_overdue: Annotated[int, Query(ge=0, le=3650)] = 0,
    section_id: Annotated[int | None, Query(ge=1)] = None,
    grade_level_id: Annotated[int | None, Query(ge=1)] = None,
    lang: Language | None = None,
) -> Response:
    """The defaulters report as XLSX."""
    data = export.defaulters(
        db,
        days_overdue=days_overdue,
        section_id=section_id,
        grade_level_id=grade_level_id,
        language=lang,
    )
    return xlsx_response(data, export_filename("defaulters"))


@router.get("/guardians/{guardian_id}/ledger-summary", response_model=FamilySummary)
def family(guardian_id: Annotated[int, Path(ge=1)], _: Reader, db: DbSession) -> FamilySummary:
    """Balances of every student linked to the guardian."""
    return service.family(db, guardian_id)


# --- reports (P7-10) --------------------------------------------------------------------------


@router.get(
    "/finance/collections",
    response_model=Collections,
    responses={200: {"content": {XLSX: {}}}},
)
def collections(
    _: Reports,
    db: DbSession,
    date_from: dt.date,
    date_to: dt.date,
    group_by: Literal["day", "method", "cashier", "fee_type"] = "day",
    format: Format = "json",
    lang: Language | None = None,
) -> Collections | Response:
    """Valid payments received between the two dates (inclusive), grouped by day, method,
    cashier or fee type, with the total. `format=xlsx` returns the same as a spreadsheet."""
    if format == "xlsx":
        data = export.collections(
            db, date_from=date_from, date_to=date_to, group_by=group_by, language=lang
        )
        return xlsx_response(data, export_filename("collections"))
    return reports.collections(db, date_from=date_from, date_to=date_to, group_by=group_by)


@router.get(
    "/finance/income-expense",
    response_model=IncomeExpense,
    responses={200: {"content": {XLSX: {}}}},
)
def income_expense(
    _: Reports,
    db: DbSession,
    year: Annotated[int, Query(ge=1, le=9999, description="In the school's calendar.")],
    format: Format = "json",
    lang: Language | None = None,
) -> IncomeExpense | Response:
    """Each month of the school year: fee income, expenses by category, payroll paid, net.
    `format=xlsx` returns the same as a spreadsheet."""
    if format == "xlsx":
        return xlsx_response(
            export.income_expense(db, year=year, language=lang), export_filename("income-expense")
        )
    return reports.income_expense(db, year=year)
