"""Payments and receipts (FR-PAY-1…3). Read: `invoices:read`; take: `payments:collect`; void:
`payments:void`."""

import datetime as dt
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status

from app.core.db import DbSession
from app.core.pagination import Page, Pagination
from app.core.permissions import Permission, require
from app.modules.payments import service
from app.modules.payments.models import PaymentMethod, PaymentStatus
from app.modules.payments.schemas import PaymentCreate, PaymentRead, PaymentSummary, PaymentVoid
from app.modules.users.models import User

router = APIRouter(prefix="/payments", tags=["payments"])

Reader = Annotated[User, Depends(require(Permission.INVOICES_READ))]
Cashier = Annotated[User, Depends(require(Permission.PAYMENTS_COLLECT))]
Voider = Annotated[User, Depends(require(Permission.PAYMENTS_VOID))]
PaymentId = Annotated[int, Path(ge=1)]


@router.post("", response_model=PaymentRead, status_code=status.HTTP_201_CREATED)
def create_payment(body: PaymentCreate, actor: Cashier, db: DbSession) -> PaymentRead:
    """Takes a payment and returns its receipt. Allocated oldest due date first unless
    `allocations` says otherwise; never more than the student owes."""
    return service.payment_read(db, service.create(db, actor=actor, data=body))


@router.get("", response_model=Page[PaymentSummary])
def list_payments(
    _: Reader,
    db: DbSession,
    params: Pagination,
    student_id: Annotated[int | None, Query(ge=1)] = None,
    date_from: dt.date | None = None,
    date_to: dt.date | None = None,
    method: PaymentMethod | None = None,
    received_by: Annotated[int | None, Query(ge=1, description="The cashier's user id.")] = None,
    status: PaymentStatus | None = None,
) -> Page[PaymentSummary]:
    """Newest first (by payment date, then receipt)."""
    return service.list_payments(
        db,
        params,
        student_id=student_id,
        date_from=date_from,
        date_to=date_to,
        method=method,
        received_by=received_by,
        status=status,
    )


@router.get("/{payment_id}", response_model=PaymentRead)
def read_payment(payment_id: PaymentId, _: Reader, db: DbSession) -> PaymentRead:
    """Receipt data."""
    return service.payment_read(db, service.get_payment(db, payment_id))


@router.post("/{payment_id}/void", response_model=PaymentRead)
def void_payment(
    payment_id: PaymentId, body: PaymentVoid, actor: Voider, db: DbSession
) -> PaymentRead:
    """Gives the invoices back what the payment took; the receipt number is never reused."""
    payment = service.void(
        db, actor=actor, payment=service.get_payment(db, payment_id), reason=body.reason
    )
    return service.payment_read(db, payment)
