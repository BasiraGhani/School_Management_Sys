"""Student ledger, outstanding balances, defaulters and the family view (FR-PAY-4, FR-PAY-5).
All need `invoices:read`. Reports return every row (no pages): their screens print and export
the whole list."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query, Response

from app.core.db import DbSession
from app.core.languages import Language
from app.core.permissions import Permission, require
from app.core.spreadsheet import XLSX, export_filename, xlsx_response
from app.modules.finance import export, service
from app.modules.finance.schemas import Defaulters, FamilySummary, Ledger, Outstanding
from app.modules.users.models import User

router = APIRouter(tags=["finance"])

Reader = Annotated[User, Depends(require(Permission.INVOICES_READ))]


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
