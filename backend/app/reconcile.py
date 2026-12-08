"""Reconciliation checks: the stored totals agree with the rows they summarise (P9-06).

Run by `seed-demo` on the data it made, and by `python -m app.cli reconcile` on any database
(read only). Each check returns the problems it found; an empty list means it holds.

- invoices: subtotal, discounts and total equal the sum of their lines; `paid_total` equals the
  valid payments allocated to them and lies between 0 and the total; the status follows from it;
- payments: a valid payment is allocated in full (the API refuses anything else);
- ledger: per student, invoiced minus paid equals what the outstanding report shows;
- marks: within 0 and the exam's maximum; a locked sheet has a mark or an absence for every
  student on it;
- results: a stored total equals the sum of its subject totals, and its percentage follows;
- payroll: each item's net is base + allowances - deductions - advance deduction;
- finance reports: the collections and income-and-expense reports add up to the payments and
  expenses tables.
"""

from collections.abc import Callable
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

import app.models  # noqa: F401  (registers every table)
from app.modules.exams.models import Exam
from app.modules.expenses.models import Expense, ExpenseStatus
from app.modules.invoices.models import Invoice, InvoiceLine, InvoiceStatus
from app.modules.marks.models import Mark, MarkSheet, SheetStatus
from app.modules.payments.models import Payment, PaymentAllocation, PaymentStatus
from app.modules.payroll.models import PayrollItem
from app.modules.results.models import AnnualResult, AnnualResultSubject

LIMIT = 20  # problems listed per check; the rest are counted


@dataclass
class CheckResult:
    name: str
    checked: int
    problems: list[str]

    @property
    def ok(self) -> bool:
        return not self.problems


def _limited(problems: list[str]) -> list[str]:
    if len(problems) <= LIMIT:
        return problems
    return [*problems[:LIMIT], f"... and {len(problems) - LIMIT} more"]


def check_invoices(db: Session) -> CheckResult:
    lines = {
        invoice_id: (amount, discount, net)
        for invoice_id, amount, discount, net in db.execute(
            select(
                InvoiceLine.invoice_id,
                func.sum(InvoiceLine.amount),
                func.sum(InvoiceLine.discount_amount),
                func.sum(InvoiceLine.net_amount),
            ).group_by(InvoiceLine.invoice_id)
        )
    }
    paid = dict(
        db.execute(
            select(PaymentAllocation.invoice_id, func.sum(PaymentAllocation.amount))
            .join(Payment, Payment.id == PaymentAllocation.payment_id)
            .where(Payment.status == PaymentStatus.VALID)
            .group_by(PaymentAllocation.invoice_id)
        ).all()
    )
    problems: list[str] = []
    invoices = db.scalars(select(Invoice)).all()
    for inv in invoices:
        amount, discount, net = lines.get(inv.id, (0, 0, 0))
        if (inv.subtotal, inv.discount_total, inv.total) != (amount, discount, net):
            problems.append(f"{inv.invoice_no}: totals do not match its lines")
        if inv.status == InvoiceStatus.VOID:
            continue
        if inv.paid_total != paid.get(inv.id, 0):
            problems.append(
                f"{inv.invoice_no}: paid {inv.paid_total}, allocations {paid.get(inv.id, 0)}"
            )
        if not 0 <= inv.paid_total <= inv.total:
            problems.append(f"{inv.invoice_no}: paid {inv.paid_total} of {inv.total}")
        expected = (
            InvoiceStatus.PAID
            if inv.paid_total >= inv.total
            else InvoiceStatus.PARTIAL
            if inv.paid_total > 0
            else InvoiceStatus.UNPAID
        )
        if inv.status != expected:
            problems.append(f"{inv.invoice_no}: status {inv.status}, expected {expected}")
    return CheckResult("invoices", len(invoices), _limited(problems))


def check_payments(db: Session) -> CheckResult:
    rows = db.execute(
        select(
            Payment.receipt_no, Payment.amount, func.coalesce(func.sum(PaymentAllocation.amount), 0)
        )
        .outerjoin(PaymentAllocation, PaymentAllocation.payment_id == Payment.id)
        .where(Payment.status == PaymentStatus.VALID)
        .group_by(Payment.id, Payment.receipt_no, Payment.amount)
    ).all()
    problems = [
        f"{receipt}: amount {amount}, allocated {allocated}"
        for receipt, amount, allocated in rows
        if amount != allocated
    ]
    return CheckResult("payments", len(rows), _limited(problems))


def check_ledger(db: Session) -> CheckResult:
    """Per student: invoiced - paid (from the payments) = outstanding (from the invoices)."""
    invoiced = dict(
        db.execute(
            select(Invoice.student_id, func.sum(Invoice.total))
            .where(Invoice.status != InvoiceStatus.VOID)
            .group_by(Invoice.student_id)
        ).all()
    )
    outstanding = dict(
        db.execute(
            select(Invoice.student_id, func.sum(Invoice.total - Invoice.paid_total))
            .where(Invoice.status != InvoiceStatus.VOID)
            .group_by(Invoice.student_id)
        ).all()
    )
    paid = dict(
        db.execute(
            select(Payment.student_id, func.sum(Payment.amount))
            .where(Payment.status == PaymentStatus.VALID)
            .group_by(Payment.student_id)
        ).all()
    )
    students = set(invoiced) | set(paid)
    problems = [
        f"student {sid}: invoiced {invoiced.get(sid, 0)} - paid {paid.get(sid, 0)} "
        f"!= outstanding {outstanding.get(sid, 0)}"
        for sid in sorted(students)
        if invoiced.get(sid, 0) - paid.get(sid, 0) != outstanding.get(sid, 0)
    ]
    return CheckResult("student ledgers", len(students), _limited(problems))


def check_marks(db: Session) -> CheckResult:
    locked = set(db.scalars(select(MarkSheet.id).where(MarkSheet.status == SheetStatus.LOCKED)))
    problems: list[str] = []
    rows = db.execute(
        select(Mark.id, Mark.marks_obtained, Mark.is_absent, Exam.max_marks, MarkSheet.id)
        .join(MarkSheet, MarkSheet.id == Mark.mark_sheet_id)
        .join(Exam, Exam.id == MarkSheet.exam_id)
    ).all()
    for mark_id, obtained, absent, maximum, sheet_id in rows:
        if obtained is not None and not 0 <= obtained <= maximum:
            problems.append(f"mark {mark_id} on sheet {sheet_id}: {obtained} of {maximum}")
        if obtained is None and not absent and sheet_id in locked:
            problems.append(f"mark {mark_id} on locked sheet {sheet_id} is empty")
    return CheckResult("marks", len(rows), _limited(problems))


def _percent_x100(total: int, max_total: int) -> int:
    if max_total == 0:
        return 0
    value = (Decimal(total) * 100 / Decimal(max_total)).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    return int(value * 100)


def check_results(db: Session) -> CheckResult:
    sums = dict(
        db.execute(
            select(
                AnnualResultSubject.annual_result_id, func.sum(AnnualResultSubject.subject_total)
            ).group_by(AnnualResultSubject.annual_result_id)
        ).all()
    )
    results = db.scalars(select(AnnualResult)).all()
    problems: list[str] = []
    for r in results:
        if r.total != sums.get(r.id, 0):
            problems.append(f"result {r.id}: total {r.total}, subjects {sums.get(r.id, 0)}")
        if r.percentage_x100 != _percent_x100(r.total, r.max_total):
            problems.append(f"result {r.id}: percentage does not follow from the total")
    return CheckResult("results", len(results), _limited(problems))


def check_payroll(db: Session) -> CheckResult:
    items = db.scalars(select(PayrollItem)).all()
    problems = [
        f"payroll item {i.id}: net {i.net_amount}"
        for i in items
        if i.net_amount != i.base_salary + i.allowances - i.deductions - i.advance_deduction
    ]
    return CheckResult("payroll", len(items), _limited(problems))


def check_reports(db: Session) -> CheckResult:
    """The finance reports agree with the tables they read."""
    from app.core.calendar import period_of
    from app.modules.finance import reports
    from app.modules.settings.service import get_school_settings

    problems: list[str] = []
    first, last = db.execute(
        select(func.min(Payment.paid_on), func.max(Payment.paid_on)).where(
            Payment.status == PaymentStatus.VALID
        )
    ).one()
    checked = 0
    if first is not None:
        collected = db.scalar(
            select(func.sum(Payment.amount)).where(Payment.status == PaymentStatus.VALID)
        )
        report = reports.collections(db, date_from=first, date_to=last, group_by="method")
        checked += 1
        if report.total != collected:
            problems.append(f"collections report {report.total} != payments {collected}")
    expenses = db.scalar(
        select(func.coalesce(func.sum(Expense.amount), 0)).where(
            Expense.status == ExpenseStatus.VALID
        )
    )
    calendar = get_school_settings(db).calendar
    years = {period_of(d, calendar)[0] for d in db.scalars(select(Expense.expense_date).distinct())}
    reported = 0
    for year in sorted(years):
        totals = reports.income_expense(db, year=year).totals
        reported += sum(c.amount for c in totals.expenses)
        checked += 1
    if years and reported != expenses:
        problems.append(f"income-expense report expenses {reported} != expenses {expenses}")
    return CheckResult("finance reports", checked, problems)


CHECKS: tuple[Callable[[Session], CheckResult], ...] = (
    check_invoices,
    check_payments,
    check_ledger,
    check_marks,
    check_results,
    check_payroll,
    check_reports,
)


def run_checks(db: Session) -> list[CheckResult]:
    return [check(db) for check in CHECKS]
