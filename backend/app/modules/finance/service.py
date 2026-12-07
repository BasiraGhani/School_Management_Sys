"""Student ledger, outstanding balances, defaulters and the family view (FR-PAY-4, FR-PAY-5).

Void invoices and void payments are shown in the ledger, flagged, and left out of every sum.
Because a payment never exceeds what is owed and an invoice with valid payments cannot be
voided, a student's balance (non-void invoices less valid payments) always equals the sum of
their open invoices' balances. An invoice is overdue when it is unpaid or part-paid and its due
date is before `clock.today()`. Each report runs a fixed number of queries, whatever the number
of sections or students.
"""

import datetime as dt
from collections import defaultdict
from typing import Any, Literal

from sqlalchemy import func, select
from sqlalchemy.orm import InstrumentedAttribute, Session

from app.core import clock
from app.core.errors import NotFound
from app.modules.classes.models import GradeLevel, Section
from app.modules.enrollments.models import Enrollment, EnrollmentStatus
from app.modules.finance.schemas import (
    Defaulter,
    Defaulters,
    FamilyMember,
    FamilySummary,
    Ledger,
    LedgerEntry,
    LedgerTotals,
    Outstanding,
    OutstandingRow,
)
from app.modules.invoices.models import Invoice, InvoiceStatus
from app.modules.payments.models import Payment, PaymentStatus
from app.modules.students.models import Guardian, Student, StudentGuardian
from app.modules.students.service import student_name

OPEN = (InvoiceStatus.UNPAID, InvoiceStatus.PARTIAL)


def _class_name(grade: str, section: str) -> str:
    return f"{grade} {section}"


def _totals(billed: int, paid: int) -> LedgerTotals:
    return LedgerTotals(billed=billed, paid=paid, balance=billed - paid)


# --- ledger -----------------------------------------------------------------------------------


def ledger(db: Session, student_id: int) -> Ledger:
    """Invoices and payments by date (invoices before payments on the same day, then by id),
    with the running balance."""
    student = db.get(Student, student_id)
    if student is None:
        raise NotFound("Student not found.")
    invoices = db.scalars(select(Invoice).where(Invoice.student_id == student_id)).all()
    payments = db.scalars(select(Payment).where(Payment.student_id == student_id)).all()
    rows: list[tuple[tuple[dt.date, int, int], LedgerEntry]] = []
    for i in invoices:
        entry = LedgerEntry(
            kind="invoice",
            id=i.id,
            date=i.issue_date,
            number=i.invoice_no,
            period_year=i.period_year,
            period_month=i.period_month,
            due_date=i.due_date,
            debit=i.total,
            credit=0,
            balance=0,
            void=i.status == InvoiceStatus.VOID,
        )
        rows.append(((i.issue_date, 0, i.id), entry))
    for p in payments:
        entry = LedgerEntry(
            kind="payment",
            id=p.id,
            date=p.paid_on,
            number=p.receipt_no,
            method=p.method.value,
            debit=0,
            credit=p.amount,
            balance=0,
            void=p.status == PaymentStatus.VOID,
        )
        rows.append(((p.paid_on, 1, p.id), entry))
    balance = billed = paid = 0
    entries: list[LedgerEntry] = []
    for _, entry in sorted(rows, key=lambda r: r[0]):
        if not entry.void:
            billed += entry.debit
            paid += entry.credit
            balance += entry.debit - entry.credit
        entries.append(entry.model_copy(update={"balance": balance}))
    return Ledger(
        student_id=student.id,
        student_name=student_name(student),
        admission_no=student.admission_no,
        entries=entries,
        totals=_totals(billed, paid),
    )


# --- outstanding ------------------------------------------------------------------------------


def outstanding(
    db: Session, group_by: Literal["section", "grade"], academic_year_id: int | None
) -> Outstanding:
    """Billed (non-void invoices), paid and outstanding by the class each invoice was issued
    for; one query."""
    billed = func.coalesce(func.sum(Invoice.total), 0)
    paid = func.coalesce(func.sum(Invoice.paid_total), 0)
    order: tuple[InstrumentedAttribute[Any], ...]
    if group_by == "section":
        keys = (Section.id, Section.name, GradeLevel.name, GradeLevel.level_number)
        order = (GradeLevel.level_number, Section.name, Section.id)
    else:
        keys = (GradeLevel.id, GradeLevel.name, GradeLevel.name, GradeLevel.level_number)
        order = (GradeLevel.level_number, GradeLevel.id)
    stmt = (
        select(*keys, billed, paid)
        .join(Enrollment, Invoice.enrollment_id == Enrollment.id)
        .join(Section, Enrollment.section_id == Section.id)
        .join(GradeLevel, Section.grade_level_id == GradeLevel.id)
        .where(Invoice.status != InvoiceStatus.VOID)
        .group_by(*dict.fromkeys(keys))
        .order_by(*order)
    )
    if academic_year_id is not None:
        stmt = stmt.where(Enrollment.academic_year_id == academic_year_id)
    rows: list[OutstandingRow] = []
    for key, name, grade, _, b, p in db.execute(stmt):
        rows.append(
            OutstandingRow(
                id=key,
                name=_class_name(grade, name) if group_by == "section" else grade,
                billed=b,
                paid=p,
                outstanding=b - p,
            )
        )
    return Outstanding(
        group_by=group_by,
        rows=rows,
        totals=_totals(sum(r.billed for r in rows), sum(r.paid for r in rows)),
    )


# --- defaulters -------------------------------------------------------------------------------


def _primary_guardians(db: Session, student_ids: list[int]) -> dict[int, Guardian]:
    found = db.execute(
        select(StudentGuardian.student_id, Guardian)
        .join(Guardian, StudentGuardian.guardian_id == Guardian.id)
        .where(StudentGuardian.student_id.in_(student_ids), StudentGuardian.is_primary)
    ).all()
    return {student_id: guardian for student_id, guardian in found}


def defaulters(
    db: Session,
    *,
    days_overdue: int,
    section_id: int | None,
    grade_level_id: int | None,
) -> Defaulters:
    """Students with an invoice more than `days_overdue` days past its due date, the longest
    overdue first. Three queries: the overdue invoices, the students, their primary guardians."""
    today = clock.today()
    stmt = (
        select(Invoice, Section.name, GradeLevel.name)
        .join(Enrollment, Invoice.enrollment_id == Enrollment.id)
        .join(Section, Enrollment.section_id == Section.id)
        .join(GradeLevel, Section.grade_level_id == GradeLevel.id)
        .where(
            Invoice.status.in_(OPEN),
            Invoice.due_date < today - dt.timedelta(days=days_overdue),
        )
        .order_by(Invoice.student_id, Invoice.due_date, Invoice.id)
    )
    if section_id is not None:
        stmt = stmt.where(Enrollment.section_id == section_id)
    if grade_level_id is not None:
        stmt = stmt.where(Section.grade_level_id == grade_level_id)
    by_student: dict[int, list[tuple[Invoice, str, str]]] = defaultdict(list)
    for invoice, section, grade in db.execute(stmt):
        by_student[invoice.student_id].append((invoice, section, grade))
    ids = list(by_student)
    students = {s.id: s for s in db.scalars(select(Student).where(Student.id.in_(ids)))}
    guardians = _primary_guardians(db, ids)
    result: list[Defaulter] = []
    for student_id, invoices in by_student.items():
        student, guardian = students[student_id], guardians.get(student_id)
        oldest = invoices[0][0].due_date
        _, section, grade = invoices[-1]
        result.append(
            Defaulter(
                student_id=student_id,
                student_name=student_name(student),
                admission_no=student.admission_no,
                section_name=_class_name(grade, section),
                overdue_balance=sum(i.total - i.paid_total for i, _, _ in invoices),
                invoices=len(invoices),
                oldest_due_date=oldest,
                days_overdue=(today - oldest).days,
                guardian_name=guardian.full_name if guardian else None,
                guardian_phone=guardian.phone if guardian else None,
            )
        )
    result.sort(key=lambda d: (d.oldest_due_date, d.student_name, d.student_id))
    return Defaulters(
        as_of=today,
        days_overdue=days_overdue,
        rows=result,
        total=sum(d.overdue_balance for d in result),
    )


# --- family -----------------------------------------------------------------------------------


def family(db: Session, guardian_id: int) -> FamilySummary:
    """Each student linked to the guardian, by name, with their balance and current class."""
    guardian = db.get(Guardian, guardian_id)
    if guardian is None:
        raise NotFound("Guardian not found.")
    students = db.scalars(
        select(Student)
        .join(StudentGuardian, StudentGuardian.student_id == Student.id)
        .where(StudentGuardian.guardian_id == guardian_id)
        .order_by(Student.first_name, Student.id)
    ).all()
    ids = [s.id for s in students]
    today = clock.today()
    sums: dict[int, list[int]] = defaultdict(lambda: [0, 0, 0])
    for student_id, total, paid_total, status, due in db.execute(
        select(
            Invoice.student_id, Invoice.total, Invoice.paid_total, Invoice.status, Invoice.due_date
        ).where(Invoice.student_id.in_(ids), Invoice.status != InvoiceStatus.VOID)
    ):
        s = sums[student_id]
        s[0] += total
        s[1] += paid_total
        if status in OPEN and due < today:
            s[2] += total - paid_total
    classes = {
        student_id: _class_name(grade, section)
        for student_id, section, grade in db.execute(
            select(Enrollment.student_id, Section.name, GradeLevel.name)
            .join(Section, Enrollment.section_id == Section.id)
            .join(GradeLevel, Section.grade_level_id == GradeLevel.id)
            .where(Enrollment.student_id.in_(ids), Enrollment.status == EnrollmentStatus.ACTIVE)
            .order_by(Enrollment.id)
        )
    }
    members = [
        FamilyMember(
            student_id=s.id,
            student_name=student_name(s),
            admission_no=s.admission_no,
            section_name=classes.get(s.id),
            billed=sums[s.id][0],
            paid=sums[s.id][1],
            balance=sums[s.id][0] - sums[s.id][1],
            overdue=sums[s.id][2],
        )
        for s in students
    ]
    return FamilySummary(
        guardian_id=guardian.id,
        guardian_name=guardian.full_name,
        phone=guardian.phone,
        students=members,
        totals=_totals(sum(m.billed for m in members), sum(m.paid for m in members)),
    )
