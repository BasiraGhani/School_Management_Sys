"""Invoices: monthly batches, invoices ahead, manual invoices, voiding (FR-FEE-4…6,
ARCHITECTURE.md §11). Services never commit; a batch is one transaction (NFR-REL-2).

A month is a month of the school's calendar. The enrollments invoiced for it are those of the
academic year that contains its first day, enrolled by its last day and not withdrawn before
its first day. A generated invoice carries `batch_key = "M:{enrollment}:{year}:{month}"`
(unique), so running a batch again creates nothing and counts it as skipped; voiding clears the
key so the month can be invoiced again. A dry run reports the same numbers and writes nothing,
not even an invoice number. Invoices keep their own amounts: later changes to fee plans or
discounts never reach them.
"""

import datetime as dt
from collections import defaultdict
from collections.abc import Sequence

from sqlalchemy import Select, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core import audit, clock
from app.core.audit import AuditAction
from app.core.calendar import month_range, period_of
from app.core.errors import Conflict, NotFound, ValidationFailed
from app.core.pagination import Page, PageParams, paginate
from app.modules.academics.models import AcademicYear
from app.modules.academics.service import ensure_year_open
from app.modules.classes.models import Section
from app.modules.enrollments.models import Enrollment, EnrollmentStatus
from app.modules.fees import calculator
from app.modules.fees.models import FeeFrequency, FeePlan, FeeType, StudentDiscount
from app.modules.invoices.models import Invoice, InvoiceLine, InvoiceStatus
from app.modules.invoices.schemas import (
    Generate,
    GenerateAhead,
    GenerateResult,
    InvoiceLineRead,
    InvoiceRead,
    InvoiceSummary,
    ManualInvoice,
    Problem,
)
from app.modules.settings.service import get_school_settings, next_number
from app.modules.students.service import student_name
from app.modules.users.models import User

OPEN = (InvoiceStatus.UNPAID, InvoiceStatus.PARTIAL)


def batch_key(enrollment_id: int, year: int, month: int) -> str:
    return f"M:{enrollment_id}:{year}:{month}"


def _month(db: Session, year: int, month: int, field: str) -> tuple[dt.date, dt.date]:
    try:
        return month_range(year, month, get_school_settings(db).calendar)
    except ValueError:
        raise ValidationFailed([{"field": field, "code": "invalid"}]) from None


def _year_containing(db: Session, day: dt.date) -> AcademicYear | None:
    return db.scalars(
        select(AcademicYear).where(AcademicYear.start_date <= day, AcademicYear.end_date >= day)
    ).first()


def _enrolled(first: dt.date, last: dt.date) -> Select[Enrollment]:
    """Enrollments that were on the roll at some point of [first, last]."""
    return (
        select(Enrollment)
        .join(Enrollment.section)
        .where(
            Enrollment.enrolled_on <= last,
            or_(Enrollment.left_on.is_(None), Enrollment.left_on >= first),
        )
        .options(
            selectinload(Enrollment.student),
            selectinload(Enrollment.section),
        )
        .order_by(Section.grade_level_id, Section.name, Enrollment.roll_no, Enrollment.id)
    )


def _charges(db: Session, year_id: int, grade_ids: set[int]) -> dict[int, list[calculator.Charge]]:
    """Per grade: the active monthly fee types with an amount in the year's plan."""
    charges: dict[int, list[calculator.Charge]] = defaultdict(list)
    for plan in db.scalars(
        select(FeePlan)
        .join(FeePlan.fee_type)
        .where(
            FeePlan.academic_year_id == year_id,
            FeePlan.grade_level_id.in_(grade_ids),
            FeeType.frequency == FeeFrequency.MONTHLY,
            FeeType.is_active.is_(True),
        )
        .options(selectinload(FeePlan.fee_type))
        .order_by(FeeType.name, FeeType.id)
    ):
        charges[plan.grade_level_id].append(
            calculator.Charge(
                fee_type_id=plan.fee_type_id, description=plan.fee_type.name, amount=plan.amount
            )
        )
    return charges


def _discounts(db: Session, enrollment_ids: Sequence[int]) -> dict[int, list[calculator.Discount]]:
    found: dict[int, list[calculator.Discount]] = defaultdict(list)
    for d in db.scalars(
        select(StudentDiscount).where(StudentDiscount.enrollment_id.in_(enrollment_ids))
    ):
        found[d.enrollment_id].append(
            calculator.Discount(
                id=d.id,
                fee_type_id=d.fee_type_id,
                kind=d.kind.value,
                value=d.value,
                valid_from=d.valid_from,
                valid_to=d.valid_to,
                is_active=d.is_active,
            )
        )
    return found


def _issue(
    db: Session,
    *,
    actor: User,
    enrollment: Enrollment,
    lines: list[calculator.Line],
    due_date: dt.date,
    period: tuple[int, int] | None,
    key: str | None,
) -> Invoice:
    settings = get_school_settings(db)
    year = period[0] if period else period_of(clock.today(), settings.calendar)[0]
    sums = calculator.totals(lines)
    invoice = Invoice(
        invoice_no=next_number(
            db,
            "invoice",
            taken=lambda n: (
                db.scalars(select(Invoice.id).where(Invoice.invoice_no == n)).first() is not None
            ),
            year=year,
        ),
        student_id=enrollment.student_id,
        enrollment_id=enrollment.id,
        period_year=period[0] if period else None,
        period_month=period[1] if period else None,
        issue_date=clock.today(),
        due_date=due_date,
        subtotal=sums.subtotal,
        discount_total=sums.discount_total,
        total=sums.total,
        paid_total=0,
        status=InvoiceStatus.PAID if sums.total == 0 else InvoiceStatus.UNPAID,
        batch_key=key,
        created_by=actor.id,
        lines=[
            InvoiceLine(
                fee_type_id=x.fee_type_id,
                description=x.description,
                amount=x.amount,
                discount_amount=x.discount_amount,
                net_amount=x.net_amount,
            )
            for x in lines
        ],
    )
    db.add(invoice)
    db.flush()
    return invoice


def _bill(
    db: Session,
    *,
    actor: User,
    enrollments: list[Enrollment],
    year: AcademicYear,
    period: tuple[int, int],
    first: dt.date,
    due_dates: dict[int, dt.date],
    dry_run: bool,
) -> GenerateResult:
    """Invoice each enrollment for `period` unless it already is."""
    keys = {e.id: batch_key(e.id, *period) for e in enrollments}
    existing = set(
        db.scalars(select(Invoice.batch_key).where(Invoice.batch_key.in_(list(keys.values()))))
    )
    charges = _charges(db, year.id, {e.section.grade_level_id for e in enrollments})
    discounts = _discounts(db, [e.id for e in enrollments])
    created = skipped = total = 0
    problems: list[Problem] = []
    for e in enrollments:
        if keys[e.id] in existing:
            skipped += 1
            continue
        grade_charges = charges.get(e.section.grade_level_id, [])
        if not grade_charges:
            problems.append(
                Problem(
                    enrollment_id=e.id,
                    student_id=e.student_id,
                    name=student_name(e.student),
                    code="no_fee_plan",
                )
            )
            continue
        lines = calculator.lines(grade_charges, discounts.get(e.id, []), first)
        total += calculator.totals(lines).total
        created += 1
        if not dry_run:
            _issue(
                db,
                actor=actor,
                enrollment=e,
                lines=lines,
                due_date=due_dates[e.id],
                period=period,
                key=keys[e.id],
            )
    return GenerateResult(
        created=created, skipped=skipped, total=total, problems=problems, dry_run=dry_run
    )


def generate(db: Session, *, actor: User, data: Generate) -> GenerateResult:
    """A month's invoices for everyone in scope (FR-FEE-4)."""
    if data.scope != "all" and data.scope_id is None:
        raise ValidationFailed([{"field": "scope_id", "code": "required"}])
    first, last = _month(db, data.period_year, data.period_month, "period_month")
    year = _year_containing(db, first)
    if year is None:
        raise ValidationFailed([{"field": "period_month", "code": "outside_year"}])
    if not data.dry_run:
        ensure_year_open(year)
    stmt = _enrolled(first, last).where(Section.academic_year_id == year.id)
    if data.scope == "grade":
        stmt = stmt.where(Section.grade_level_id == data.scope_id)
    elif data.scope == "section":
        stmt = stmt.where(Enrollment.section_id == data.scope_id)
    elif data.scope == "enrollment":
        stmt = stmt.where(Enrollment.id == data.scope_id)
    enrollments = list(db.scalars(stmt))
    period = (data.period_year, data.period_month)
    result = _bill(
        db,
        actor=actor,
        enrollments=enrollments,
        year=year,
        period=period,
        first=first,
        due_dates={e.id: data.due_date for e in enrollments},
        dry_run=data.dry_run,
    )
    if not data.dry_run and result.created:
        audit.record(
            db,
            actor,
            AuditAction.GENERATE,
            "invoice_batch",
            None,
            f"Generated {result.created} invoice(s) for {data.period_year}/{data.period_month:02d}"
            f" ({data.scope}): {result.skipped} already invoiced, "
            f"{len(result.problems)} without a fee plan",
            {"created": [None, result.created], "total": [None, result.total]},
        )
    return result


def generate_ahead(db: Session, *, actor: User, data: GenerateAhead) -> GenerateResult:
    """Invoices for coming months of one student, to pay in advance (FR-FEE-4)."""
    enrollment = _enrollment(db, data.enrollment_id)
    if len(data.due_dates) != len(data.periods):
        raise ValidationFailed([{"field": "due_dates", "code": "count_mismatch"}])
    year = enrollment.academic_year
    ensure_year_open(year)
    if enrollment.status != EnrollmentStatus.ACTIVE:
        raise Conflict("This enrollment is no longer active.", code="enrollment_not_active")
    created = skipped = total = 0
    problems: list[Problem] = []
    for index, (period, due) in enumerate(zip(data.periods, data.due_dates, strict=True)):
        first, _ = _month(db, period.year, period.month, f"periods.{index}.month")
        if not year.start_date <= first <= year.end_date:
            raise ValidationFailed([{"field": f"periods.{index}", "code": "outside_year"}])
        result = _bill(
            db,
            actor=actor,
            enrollments=[enrollment],
            year=year,
            period=(period.year, period.month),
            first=first,
            due_dates={enrollment.id: due},
            dry_run=False,
        )
        created += result.created
        skipped += result.skipped
        total += result.total
        problems.extend(result.problems)
    if created:
        audit.record(
            db,
            actor,
            AuditAction.GENERATE,
            "invoice_batch",
            None,
            f"Generated {created} invoice(s) ahead for {student_name(enrollment.student)}",
            {"created": [None, created], "total": [None, total]},
        )
    return GenerateResult(
        created=created, skipped=skipped, total=total, problems=problems, dry_run=False
    )


def create_manual(db: Session, *, actor: User, data: ManualInvoice) -> Invoice:
    """An invoice for any fee types of one student; amounts default from the fee plan
    (FR-FEE-5). Discounts that apply today are applied."""
    enrollment = _enrollment(db, data.enrollment_id)
    ensure_year_open(enrollment.academic_year)
    fee_types = {
        f.id: f
        for f in db.scalars(
            select(FeeType).where(FeeType.id.in_([x.fee_type_id for x in data.lines]))
        )
    }
    plan = {
        p.fee_type_id: p.amount
        for p in db.scalars(
            select(FeePlan).where(
                FeePlan.academic_year_id == enrollment.academic_year_id,
                FeePlan.grade_level_id == enrollment.section.grade_level_id,
            )
        )
    }
    errors: list[dict[str, str]] = []
    charges: list[calculator.Charge] = []
    for index, item in enumerate(data.lines):
        fee_type = fee_types.get(item.fee_type_id)
        if fee_type is None:
            errors.append({"field": f"lines.{index}.fee_type_id", "code": "not_found"})
            continue
        amount = item.amount if item.amount is not None else plan.get(item.fee_type_id)
        if amount is None:
            errors.append({"field": f"lines.{index}.amount", "code": "no_fee_plan"})
            continue
        charges.append(
            calculator.Charge(
                fee_type_id=fee_type.id,
                description=item.description or fee_type.name,
                amount=amount,
            )
        )
    if errors:
        raise ValidationFailed(errors)
    lines = calculator.lines(charges, _discounts(db, [enrollment.id])[enrollment.id], clock.today())
    invoice = _issue(
        db,
        actor=actor,
        enrollment=enrollment,
        lines=lines,
        due_date=data.due_date,
        period=None,
        key=None,
    )
    audit.record(
        db,
        actor,
        AuditAction.CREATE,
        "invoice",
        invoice.id,
        f"Issued invoice {invoice.invoice_no} to {student_name(enrollment.student)}: "
        f"{invoice.total}",
        {"total": [None, invoice.total]},
    )
    return get_invoice(db, invoice.id)


# --- read -------------------------------------------------------------------------------------


def _enrollment(db: Session, enrollment_id: int) -> Enrollment:
    enrollment = db.scalars(
        select(Enrollment)
        .where(Enrollment.id == enrollment_id)
        .options(
            selectinload(Enrollment.student),
            selectinload(Enrollment.section),
            selectinload(Enrollment.academic_year),
        )
    ).one_or_none()
    if enrollment is None:
        raise ValidationFailed([{"field": "enrollment_id", "code": "not_found"}])
    return enrollment


def _invoices() -> Select[Invoice]:
    return select(Invoice).options(
        selectinload(Invoice.student),
        selectinload(Invoice.enrollment)
        .selectinload(Enrollment.section)
        .selectinload(Section.grade_level),
        selectinload(Invoice.lines),
        selectinload(Invoice.creator),
        selectinload(Invoice.voider),
    )


def get_invoice(db: Session, invoice_id: int) -> Invoice:
    invoice = db.scalars(_invoices().where(Invoice.id == invoice_id)).one_or_none()
    if invoice is None:
        raise NotFound("Invoice not found.")
    return invoice


def _summary(i: Invoice) -> dict[str, object]:
    return {
        "id": i.id,
        "invoice_no": i.invoice_no,
        "student_id": i.student_id,
        "student_name": student_name(i.student),
        "admission_no": i.student.admission_no,
        "enrollment_id": i.enrollment_id,
        "section_name": f"{i.enrollment.section.grade_level.name} {i.enrollment.section.name}",
        "period_year": i.period_year,
        "period_month": i.period_month,
        "issue_date": i.issue_date,
        "due_date": i.due_date,
        "total": i.total,
        "paid_total": i.paid_total,
        "balance": 0 if i.status == InvoiceStatus.VOID else i.total - i.paid_total,
        "status": i.status,
        "overdue": i.status in OPEN and i.due_date < clock.today(),
    }


def invoice_summary(i: Invoice) -> InvoiceSummary:
    return InvoiceSummary.model_validate(_summary(i))


def invoice_read(i: Invoice) -> InvoiceRead:
    return InvoiceRead.model_validate(
        {
            **_summary(i),
            "subtotal": i.subtotal,
            "discount_total": i.discount_total,
            "lines": [InvoiceLineRead.model_validate(x) for x in i.lines],
            "created_by": i.creator.full_name,
            "void_reason": i.void_reason,
            "voided_by": i.voider.full_name if i.voider else None,
            "voided_at": i.voided_at,
        }
    )


def list_invoices(
    db: Session,
    params: PageParams,
    *,
    student_id: int | None,
    section_id: int | None,
    status: InvoiceStatus | None,
    period_year: int | None,
    period_month: int | None,
    overdue: bool | None,
) -> Page[InvoiceSummary]:
    """Newest first."""
    stmt = _invoices().join(Invoice.enrollment)
    if student_id is not None:
        stmt = stmt.where(Invoice.student_id == student_id)
    if section_id is not None:
        stmt = stmt.where(Enrollment.section_id == section_id)
    if status is not None:
        stmt = stmt.where(Invoice.status == status)
    if period_year is not None:
        stmt = stmt.where(Invoice.period_year == period_year)
    if period_month is not None:
        stmt = stmt.where(Invoice.period_month == period_month)
    if overdue is True:
        stmt = stmt.where(Invoice.status.in_(OPEN), Invoice.due_date < clock.today())
    stmt = stmt.order_by(Invoice.issue_date.desc(), Invoice.id.desc())
    return paginate(db, stmt, params).map(invoice_summary)


# --- void -------------------------------------------------------------------------------------


def void(db: Session, *, actor: User, invoice: Invoice, reason: str) -> Invoice:
    """FR-FEE-6: only an invoice nothing has been paid towards (409 `invoice_has_payments`).
    Clears the batch key so the month can be invoiced again."""
    if invoice.status == InvoiceStatus.VOID:
        raise Conflict("This invoice is void already.", code="invalid_transition")
    if invoice.paid_total > 0:
        raise Conflict(
            "Payments are allocated to this invoice; void those payments first.",
            code="invoice_has_payments",
        )
    before = invoice.status
    invoice.status = InvoiceStatus.VOID
    invoice.void_reason = reason
    invoice.voided_by = actor.id
    invoice.voided_at = clock.now_utc()
    invoice.batch_key = None
    db.flush()
    audit.record(
        db,
        actor,
        AuditAction.VOID,
        "invoice",
        invoice.id,
        f"Voided invoice {invoice.invoice_no}: {reason}",
        {"status": [before.value, InvoiceStatus.VOID.value], "reason": [None, reason]},
    )
    db.expire(invoice)
    return get_invoice(db, invoice.id)
