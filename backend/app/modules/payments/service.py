"""Payments, their allocation to invoices, receipts and voids (FR-PAY-1…3, ARCHITECTURE.md §11).
Services never commit: a payment, its allocations and the invoices it touches are written in
one transaction, and so is a void (NFR-REL-2).

A payment is at most what the student owes over their open invoices (409
`exceeds_outstanding`; no credit balances in v1). It goes to the oldest due date first unless
the cashier allocates it by hand, in which case the amounts must add up to the payment and none
may exceed its invoice's balance. Each touched invoice's `paid_total` and status follow. A void
gives the invoices back what the payment took; the payment, its allocations and its receipt
number stay (NFR-DATA-1).
"""

import datetime as dt
from collections.abc import Sequence

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session, selectinload

from app.core import audit, clock
from app.core.audit import AuditAction
from app.core.errors import Conflict, FieldError, NotFound, ValidationFailed
from app.core.pagination import Page, PageParams, paginate
from app.modules.classes.models import Section
from app.modules.enrollments.models import Enrollment
from app.modules.fees import allocation
from app.modules.invoices.models import Invoice, InvoiceStatus
from app.modules.payments.models import Payment, PaymentAllocation, PaymentMethod, PaymentStatus
from app.modules.payments.schemas import (
    AllocationRead,
    PaymentCreate,
    PaymentRead,
    PaymentSummary,
    SchoolHeader,
)
from app.modules.settings.service import get_school_settings, next_number
from app.modules.students.models import Student
from app.modules.students.service import student_name
from app.modules.users.models import User

OPEN = (InvoiceStatus.UNPAID, InvoiceStatus.PARTIAL)


def _settle(invoice: Invoice) -> None:
    """Status from `paid_total`."""
    if invoice.paid_total <= 0:
        invoice.status = InvoiceStatus.UNPAID
    elif invoice.paid_total < invoice.total:
        invoice.status = InvoiceStatus.PARTIAL
    else:
        invoice.status = InvoiceStatus.PAID


def _open_invoices(db: Session, student_id: int) -> list[Invoice]:
    """Locked for the rest of the transaction on PostgreSQL, so two cashiers cannot both take
    the same balance."""
    return list(
        db.scalars(
            select(Invoice)
            .where(Invoice.student_id == student_id, Invoice.status.in_(OPEN))
            .order_by(Invoice.due_date, Invoice.id)
            .with_for_update()
        )
    )


def _allocate(data: PaymentCreate, invoices: Sequence[Invoice]) -> list[allocation.Allocation]:
    open_ = [allocation.OpenInvoice(i.id, i.due_date, i.total - i.paid_total) for i in invoices]
    owed = allocation.outstanding(open_)
    if data.amount > owed:
        raise Conflict(
            "The amount is more than the student owes.",
            code="exceeds_outstanding",
            details={"outstanding": owed},
        )
    if data.allocations is None:
        return allocation.oldest_first(data.amount, open_)
    manual = [allocation.Allocation(a.invoice_id, a.amount) for a in data.allocations]
    problems = allocation.check(data.amount, open_, manual)
    if problems:
        fields: list[FieldError] = [
            {
                "field": "allocations" if p.index is None else f"allocations.{p.index}.{p.field}",
                "code": p.code,
            }
            for p in problems
        ]
        raise ValidationFailed(fields)
    return manual


def create(db: Session, *, actor: User, data: PaymentCreate) -> Payment:
    if db.get(Student, data.student_id) is None:
        raise ValidationFailed([{"field": "student_id", "code": "not_found"}])
    invoices = _open_invoices(db, data.student_id)
    shares = _allocate(data, invoices)
    payment = Payment(
        receipt_no=next_number(db, "receipt"),
        student_id=data.student_id,
        paid_on=data.paid_on,
        amount=data.amount,
        method=data.method,
        reference=data.reference,
        note=data.note,
        received_by=actor.id,
        status=PaymentStatus.VALID,
    )
    db.add(payment)
    db.flush()
    by_id = {i.id: i for i in invoices}
    for share in shares:
        invoice = by_id[share.invoice_id]
        db.add(PaymentAllocation(payment_id=payment.id, invoice_id=invoice.id, amount=share.amount))
        invoice.paid_total += share.amount
        _settle(invoice)
    db.flush()
    audit.record(
        db,
        actor,
        AuditAction.CREATE,
        "payment",
        payment.id,
        f"Payment {payment.receipt_no} of {payment.amount}",
        {
            "student_id": [None, payment.student_id],
            "amount": [None, payment.amount],
            "method": [None, payment.method.value],
            "allocations": [
                None,
                [{"invoice": by_id[s.invoice_id].invoice_no, "amount": s.amount} for s in shares],
            ],
        },
    )
    return get_payment(db, payment.id)


def void(db: Session, *, actor: User, payment: Payment, reason: str) -> Payment:
    """FR-PAY-3: each invoice gets back what this payment took; the receipt number stays."""
    if payment.status == PaymentStatus.VOID:
        raise Conflict("This payment is void already.", code="invalid_transition")
    invoices = {
        i.id: i
        for i in db.scalars(
            select(Invoice)
            .where(Invoice.id.in_([a.invoice_id for a in payment.allocations]))
            .with_for_update()
        )
    }
    for share in payment.allocations:
        invoice = invoices[share.invoice_id]
        invoice.paid_total -= share.amount
        _settle(invoice)
    payment.status = PaymentStatus.VOID
    payment.void_reason = reason
    payment.voided_by = actor.id
    payment.voided_at = clock.now_utc()
    db.flush()
    audit.record(
        db,
        actor,
        AuditAction.VOID,
        "payment",
        payment.id,
        f"Voided payment {payment.receipt_no}: {reason}",
        {"status": [PaymentStatus.VALID.value, PaymentStatus.VOID.value], "reason": [None, reason]},
    )
    db.expire(payment)
    return get_payment(db, payment.id)


# --- read -------------------------------------------------------------------------------------


def _payments() -> Select[Payment]:
    return select(Payment).options(
        selectinload(Payment.student),
        selectinload(Payment.receiver),
        selectinload(Payment.voider),
        selectinload(Payment.allocations)
        .selectinload(PaymentAllocation.invoice)
        .options(
            selectinload(Invoice.lines),
            selectinload(Invoice.enrollment)
            .selectinload(Enrollment.section)
            .selectinload(Section.grade_level),
        ),
    )


def get_payment(db: Session, payment_id: int) -> Payment:
    payment = db.scalars(_payments().where(Payment.id == payment_id)).one_or_none()
    if payment is None:
        raise NotFound("Payment not found.")
    return payment


def _summary(p: Payment) -> dict[str, object]:
    return {
        "id": p.id,
        "receipt_no": p.receipt_no,
        "student_id": p.student_id,
        "student_name": student_name(p.student),
        "admission_no": p.student.admission_no,
        "paid_on": p.paid_on,
        "amount": p.amount,
        "method": p.method,
        "reference": p.reference,
        "received_by": p.receiver.full_name,
        "status": p.status,
    }


def payment_summary(p: Payment) -> PaymentSummary:
    return PaymentSummary.model_validate(_summary(p))


def _balance_after(db: Session, p: Payment) -> int:
    """Invoices issued by the time of the payment (not void), less valid payments up to it."""
    billed = db.scalar(
        select(func.coalesce(func.sum(Invoice.total), 0)).where(
            Invoice.student_id == p.student_id,
            Invoice.status != InvoiceStatus.VOID,
            Invoice.created_at <= p.created_at,
        )
    )
    paid = db.scalar(
        select(func.coalesce(func.sum(Payment.amount), 0)).where(
            Payment.student_id == p.student_id,
            Payment.status == PaymentStatus.VALID,
            Payment.id < p.id,
        )
    )
    return int(billed or 0) - int(paid or 0) - p.amount


def payment_read(db: Session, p: Payment) -> PaymentRead:
    settings = get_school_settings(db)
    shares = sorted(p.allocations, key=lambda a: (a.invoice.due_date, a.invoice_id))
    section = shares[-1].invoice.enrollment.section if shares else None
    return PaymentRead.model_validate(
        {
            **_summary(p),
            "note": p.note,
            "father_name": p.student.father_name,
            "section_name": f"{section.grade_level.name} {section.name}" if section else None,
            "allocations": [
                AllocationRead(
                    invoice_id=a.invoice_id,
                    invoice_no=a.invoice.invoice_no,
                    period_year=a.invoice.period_year,
                    period_month=a.invoice.period_month,
                    description=", ".join(x.description for x in a.invoice.lines),
                    amount=a.amount,
                )
                for a in shares
            ],
            "balance_after": _balance_after(db, p),
            "school": SchoolHeader.model_validate(settings, from_attributes=True),
            "created_at": p.created_at,
            "void_reason": p.void_reason,
            "voided_by": p.voider.full_name if p.voider else None,
            "voided_at": p.voided_at,
        }
    )


def list_payments(
    db: Session,
    params: PageParams,
    *,
    student_id: int | None,
    date_from: dt.date | None,
    date_to: dt.date | None,
    method: PaymentMethod | None,
    received_by: int | None,
    status: PaymentStatus | None,
) -> Page[PaymentSummary]:
    """Newest first."""
    stmt = select(Payment).options(selectinload(Payment.student), selectinload(Payment.receiver))
    if student_id is not None:
        stmt = stmt.where(Payment.student_id == student_id)
    if date_from is not None:
        stmt = stmt.where(Payment.paid_on >= date_from)
    if date_to is not None:
        stmt = stmt.where(Payment.paid_on <= date_to)
    if method is not None:
        stmt = stmt.where(Payment.method == method)
    if received_by is not None:
        stmt = stmt.where(Payment.received_by == received_by)
    if status is not None:
        stmt = stmt.where(Payment.status == status)
    stmt = stmt.order_by(Payment.paid_on.desc(), Payment.id.desc())
    return paginate(db, stmt, params).map(payment_summary)
