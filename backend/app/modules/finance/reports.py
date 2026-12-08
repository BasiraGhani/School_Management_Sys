"""Collections and income versus expense (FR-FIN-1, FR-FIN-2, ARCHITECTURE.md §11).

Only valid payments and valid expenses count; payroll counts when paid, by its payment date.

Collections by fee type split each payment over the lines of the invoices it paid: within an
invoice, valid allocations (in the order they were made) fill its lines in line order, each up
to its net amount, so the fee-type amounts always add up to the payments exactly. Each report
runs a fixed number of queries; dates are bucketed in Python (CLAUDE.md rule 6).
"""

import datetime as dt
from collections import defaultdict
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.calendar import month_range
from app.core.errors import ValidationFailed
from app.modules.expenses.models import Expense, ExpenseCategory, ExpenseStatus
from app.modules.fees.models import FeeType
from app.modules.finance.schemas import (
    CategoryAmount,
    CollectionRow,
    Collections,
    IncomeExpense,
    IncomeExpenseMonth,
    IncomeExpenseTotals,
    ReportCategory,
)
from app.modules.invoices.models import InvoiceLine
from app.modules.payments.models import Payment, PaymentAllocation, PaymentStatus
from app.modules.payroll.models import PayrollItem, PayrollRun, PayrollStatus
from app.modules.settings.service import get_school_settings
from app.modules.users.models import User

GroupBy = Literal["day", "method", "cashier", "fee_type"]

# --- collections ------------------------------------------------------------------------------


def _fee_type_shares(db: Session, payment_ids: set[int]) -> dict[int, dict[int, int]]:
    """For each of the payments, how much went to each fee type."""
    if not payment_ids:
        return {}
    invoice_ids = set(
        db.scalars(
            select(PaymentAllocation.invoice_id).where(
                PaymentAllocation.payment_id.in_(payment_ids)
            )
        )
    )
    # Every valid allocation to those invoices, in the order made, and each invoice's lines.
    allocations = db.execute(
        select(PaymentAllocation.invoice_id, PaymentAllocation.payment_id, PaymentAllocation.amount)
        .join(Payment, PaymentAllocation.payment_id == Payment.id)
        .where(
            PaymentAllocation.invoice_id.in_(invoice_ids),
            Payment.status == PaymentStatus.VALID,
        )
        .order_by(PaymentAllocation.invoice_id, PaymentAllocation.id)
    ).all()
    lines: dict[int, list[tuple[int, int]]] = defaultdict(list)
    for invoice_id, fee_type_id, net in db.execute(
        select(InvoiceLine.invoice_id, InvoiceLine.fee_type_id, InvoiceLine.net_amount)
        .where(InvoiceLine.invoice_id.in_(invoice_ids))
        .order_by(InvoiceLine.invoice_id, InvoiceLine.id)
    ):
        lines[invoice_id].append((fee_type_id, net))

    shares: dict[int, dict[int, int]] = defaultdict(lambda: defaultdict(int))
    filled: dict[int, int] = defaultdict(int)  # how much of each invoice earlier allocations took
    for invoice_id, payment_id, amount in allocations:
        start, end = filled[invoice_id], filled[invoice_id] + amount
        filled[invoice_id] = end
        if payment_id not in payment_ids:
            continue
        offset = 0
        for fee_type_id, net in lines[invoice_id]:
            overlap = min(end, offset + net) - max(start, offset)
            if overlap > 0:
                shares[payment_id][fee_type_id] += overlap
            offset += net
    return shares


def collections(
    db: Session, *, date_from: dt.date, date_to: dt.date, group_by: GroupBy
) -> Collections:
    if date_to < date_from:
        raise ValidationFailed([{"field": "date_to", "code": "end_before_start"}])
    payments = db.execute(
        select(Payment.id, Payment.paid_on, Payment.method, Payment.received_by, Payment.amount)
        .where(
            Payment.status == PaymentStatus.VALID,
            Payment.paid_on >= date_from,
            Payment.paid_on <= date_to,
        )
        .order_by(Payment.id)
    ).all()
    amounts: dict[str, int] = defaultdict(int)
    counted: dict[str, set[int]] = defaultdict(set)
    labels: dict[str, str] = {}
    if group_by == "fee_type":
        shares = _fee_type_shares(db, {p.id for p in payments})
        for payment_id, by_type in shares.items():
            for fee_type_id, amount in by_type.items():
                amounts[str(fee_type_id)] += amount
                counted[str(fee_type_id)].add(payment_id)
        ids = [int(k) for k in amounts]
        for fee_type_id, name in db.execute(
            select(FeeType.id, FeeType.name).where(FeeType.id.in_(ids))
        ):
            labels[str(fee_type_id)] = name
    else:
        for p in payments:
            if group_by == "day":
                key = p.paid_on.isoformat()
            elif group_by == "method":
                key = p.method.value
            else:
                key = str(p.received_by)
            amounts[key] += p.amount
            counted[key].add(p.id)
        if group_by == "cashier":
            ids = [int(k) for k in amounts]
            for user_id, name in db.execute(
                select(User.id, User.full_name).where(User.id.in_(ids))
            ):
                labels[str(user_id)] = name
    rows = [
        CollectionRow(
            key=key, label=labels.get(key, key), payments=len(counted[key]), amount=amounts[key]
        )
        for key in amounts
    ]
    if group_by == "day":
        rows.sort(key=lambda r: r.key)
    else:
        rows.sort(key=lambda r: (-r.amount, r.label))
    return Collections(
        date_from=date_from,
        date_to=date_to,
        group_by=group_by,
        rows=rows,
        payments=len(payments),
        total=sum(p.amount for p in payments),
    )


# --- income and expense -----------------------------------------------------------------------


def income_expense(db: Session, *, year: int) -> IncomeExpense:
    """Each month of `year` in the school's calendar."""
    calendar = get_school_settings(db).calendar
    try:
        months = [(m, *month_range(year, m, calendar)) for m in range(1, 13)]
    except ValueError:
        raise ValidationFailed([{"field": "year", "code": "invalid"}]) from None
    first, last = months[0][1], months[-1][2]

    def month_of(day: dt.date) -> int:
        return next(m for m, start, end in months if start <= day <= end)

    income: dict[int, int] = defaultdict(int)
    for day, amount in db.execute(
        select(Payment.paid_on, func.sum(Payment.amount))
        .where(
            Payment.status == PaymentStatus.VALID,
            Payment.paid_on >= first,
            Payment.paid_on <= last,
        )
        .group_by(Payment.paid_on)
    ):
        income[month_of(day)] += int(amount)

    spent: dict[int, dict[int, int]] = defaultdict(lambda: defaultdict(int))
    for day, category_id, amount in db.execute(
        select(Expense.expense_date, Expense.category_id, func.sum(Expense.amount))
        .where(
            Expense.status == ExpenseStatus.VALID,
            Expense.expense_date >= first,
            Expense.expense_date <= last,
        )
        .group_by(Expense.expense_date, Expense.category_id)
    ):
        spent[month_of(day)][category_id] += int(amount)

    payroll: dict[int, int] = defaultdict(int)
    for paid_on, amount in db.execute(
        select(PayrollRun.paid_on, func.sum(PayrollItem.net_amount))
        .join(PayrollItem, PayrollItem.payroll_run_id == PayrollRun.id)
        .where(
            PayrollRun.status == PayrollStatus.PAID,
            PayrollRun.paid_on >= first,
            PayrollRun.paid_on <= last,
        )
        .group_by(PayrollRun.paid_on)
    ):
        if paid_on is not None:
            payroll[month_of(paid_on)] += int(amount)

    used = sorted({c for by_cat in spent.values() for c in by_cat})
    categories = [
        ReportCategory(id=c_id, name=name)
        for c_id, name in db.execute(
            select(ExpenseCategory.id, ExpenseCategory.name)
            .where(ExpenseCategory.id.in_(used))
            .order_by(ExpenseCategory.name, ExpenseCategory.id)
        )
    ]
    rows: list[IncomeExpenseMonth] = []
    for m, start, end in months:
        by_cat = spent.get(m, {})
        expense_total = sum(by_cat.values()) + payroll[m]
        rows.append(
            IncomeExpenseMonth(
                month=m,
                first_day=start,
                last_day=end,
                income=income[m],
                expenses=[
                    CategoryAmount(category_id=c.id, amount=by_cat.get(c.id, 0)) for c in categories
                ],
                payroll=payroll[m],
                expense_total=expense_total,
                net=income[m] - expense_total,
            )
        )
    total_income = sum(r.income for r in rows)
    total_expense = sum(r.expense_total for r in rows)
    return IncomeExpense(
        year=year,
        categories=categories,
        months=rows,
        totals=IncomeExpenseTotals(
            income=total_income,
            expenses=[
                CategoryAmount(category_id=c.id, amount=sum(spent[m].get(c.id, 0) for m in spent))
                for c in categories
            ],
            payroll=sum(payroll.values()),
            expense_total=total_expense,
            net=total_income - total_expense,
        ),
    )
