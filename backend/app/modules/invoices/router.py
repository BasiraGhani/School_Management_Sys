"""Invoices (FR-FEE-4…6). Read: `invoices:read`; issue and void: `invoices:manage`."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status

from app.core.db import DbSession
from app.core.pagination import Page, Pagination
from app.core.permissions import Permission, require
from app.modules.invoices import service
from app.modules.invoices.models import InvoiceStatus
from app.modules.invoices.schemas import (
    Generate,
    GenerateAhead,
    GenerateResult,
    InvoiceRead,
    InvoiceSummary,
    InvoiceVoid,
    ManualInvoice,
)
from app.modules.users.models import User

router = APIRouter(prefix="/invoices", tags=["invoices"])

Reader = Annotated[User, Depends(require(Permission.INVOICES_READ))]
Manager = Annotated[User, Depends(require(Permission.INVOICES_MANAGE))]
InvoiceId = Annotated[int, Path(ge=1)]


@router.post("/generate", response_model=GenerateResult)
def generate(body: Generate, actor: Manager, db: DbSession) -> GenerateResult:
    """One invoice per enrollment in scope for a month of the school calendar; running it again
    skips those already invoiced. `dry_run` writes nothing."""
    return service.generate(db, actor=actor, data=body)


@router.post("/generate-ahead", response_model=GenerateResult)
def generate_ahead(body: GenerateAhead, actor: Manager, db: DbSession) -> GenerateResult:
    """Coming months' invoices for one student, to pay in advance."""
    return service.generate_ahead(db, actor=actor, data=body)


@router.post("", response_model=InvoiceRead, status_code=status.HTTP_201_CREATED)
def create_invoice(body: ManualInvoice, actor: Manager, db: DbSession) -> InvoiceRead:
    """A manual invoice; each line's amount defaults to the fee plan's."""
    return service.invoice_read(service.create_manual(db, actor=actor, data=body))


@router.get("", response_model=Page[InvoiceSummary])
def list_invoices(
    _: Reader,
    db: DbSession,
    params: Pagination,
    student_id: Annotated[int | None, Query(ge=1)] = None,
    section_id: Annotated[int | None, Query(ge=1)] = None,
    status: InvoiceStatus | None = None,
    period_year: Annotated[int | None, Query(ge=1)] = None,
    period_month: Annotated[int | None, Query(ge=1, le=12)] = None,
    overdue: bool | None = None,
) -> Page[InvoiceSummary]:
    """Newest first. `overdue`: unpaid or part-paid and past the due date."""
    return service.list_invoices(
        db,
        params,
        student_id=student_id,
        section_id=section_id,
        status=status,
        period_year=period_year,
        period_month=period_month,
        overdue=overdue,
    )


@router.get("/{invoice_id}", response_model=InvoiceRead)
def read_invoice(invoice_id: InvoiceId, _: Reader, db: DbSession) -> InvoiceRead:
    return service.invoice_read(service.get_invoice(db, invoice_id))


@router.post("/{invoice_id}/void", response_model=InvoiceRead)
def void_invoice(
    invoice_id: InvoiceId, body: InvoiceVoid, actor: Manager, db: DbSession
) -> InvoiceRead:
    """Only when nothing has been paid towards it; frees its month for a new invoice."""
    invoice = service.void(
        db, actor=actor, invoice=service.get_invoice(db, invoice_id), reason=body.reason
    )
    return service.invoice_read(invoice)
