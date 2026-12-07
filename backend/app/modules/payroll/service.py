"""Salary advances and monthly payroll (FR-PRL-1…3, ARCHITECTURE.md §11). Services never commit.

A run covers one month of the school calendar (one run per month, 409 `duplicate`). It holds an
item for each member of staff on the staff for some of that month: hired by its last day (or
with no hire date) and not left before its first day (`left_on` after it). Each item keeps the
base salary it was created with, so later salary changes do not reach it, and suggests an
advance deduction: what the person still owes in advances, at most their base salary.

Items can be changed while the run is a draft (409 `payroll_locked` afterwards); an advance
deduction may not exceed what the person owes in advances (422 `exceeds_outstanding`) and the
net may not be negative (422 `negative_net`). Finalising settles each item's advance deduction
against that person's advances, oldest first (see `rules`), and checks again that nobody owes
less than is deducted (409 `exceeds_outstanding`). An admin may reopen a finalised run that is
not yet paid, which gives the settled amounts back exactly. Paying records the date and method.
"""

import datetime as dt
from collections import defaultdict
from collections.abc import Iterable
from typing import Any

from sqlalchemy import ColumnElement, and_, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core import audit, clock
from app.core.audit import AuditAction
from app.core.calendar import month_range
from app.core.errors import Conflict, Forbidden, NotFound, ValidationFailed
from app.core.pagination import Page, PageParams, paginate
from app.core.permissions import Role
from app.modules.payroll import rules
from app.modules.payroll.models import PayrollItem, PayrollRun, PayrollStatus, StaffAdvance
from app.modules.payroll.schemas import (
    AdvanceCreate,
    AdvanceRead,
    ItemRead,
    ItemUpdate,
    RefreshResult,
    RunCreate,
    RunPay,
    RunRead,
    RunSummary,
    RunTotals,
)
from app.modules.settings.service import get_school_settings
from app.modules.staff.models import Staff, StaffStatus
from app.modules.staff.service import staff_name
from app.modules.users.models import User

ITEM_FIELDS = ("allowances", "deductions", "advance_deduction", "net_amount", "note")

# --- advances ---------------------------------------------------------------------------------


def get_staff(db: Session, staff_id: int) -> Staff:
    staff = db.get(Staff, staff_id)
    if staff is None:
        raise NotFound("Staff member not found.")
    return staff


def advance_read(a: StaffAdvance) -> AdvanceRead:
    return AdvanceRead(
        id=a.id,
        staff_id=a.staff_id,
        staff_name=staff_name(a.staff),
        staff_no=a.staff.staff_no,
        advance_date=a.advance_date,
        amount=a.amount,
        settled_amount=a.settled_amount,
        outstanding=a.amount - a.settled_amount,
        note=a.note,
        created_by=a.creator.full_name,
    )


def create_advance(db: Session, *, actor: User, staff: Staff, data: AdvanceCreate) -> AdvanceRead:
    advance = StaffAdvance(
        staff_id=staff.id,
        advance_date=data.advance_date,
        amount=data.amount,
        settled_amount=0,
        note=data.note,
        created_by=actor.id,
    )
    db.add(advance)
    db.flush()
    audit.record(
        db,
        actor,
        AuditAction.CREATE,
        "staff_advance",
        advance.id,
        f"Advance of {advance.amount} to {staff_name(staff)}",
        {
            "staff_id": [None, staff.id],
            "advance_date": [None, advance.advance_date],
            "amount": [None, advance.amount],
        },
    )
    db.refresh(advance)
    return advance_read(advance)


def list_advances(
    db: Session, params: PageParams, *, staff_id: int | None, outstanding: bool | None
) -> Page[AdvanceRead]:
    """Newest first."""
    stmt = select(StaffAdvance).options(
        selectinload(StaffAdvance.staff), selectinload(StaffAdvance.creator)
    )
    if staff_id is not None:
        stmt = stmt.where(StaffAdvance.staff_id == staff_id)
    if outstanding is True:
        stmt = stmt.where(StaffAdvance.settled_amount < StaffAdvance.amount)
    elif outstanding is False:
        stmt = stmt.where(StaffAdvance.settled_amount >= StaffAdvance.amount)
    stmt = stmt.order_by(StaffAdvance.advance_date.desc(), StaffAdvance.id.desc())
    return paginate(db, stmt, params).map(advance_read)


def _advances(
    db: Session, staff_ids: Iterable[int], *, lock: bool = False
) -> dict[int, list[StaffAdvance]]:
    """Each person's advances in the order they were recorded."""
    ids = list(staff_ids)
    stmt = select(StaffAdvance).where(StaffAdvance.staff_id.in_(ids)).order_by(StaffAdvance.id)
    if lock:
        stmt = stmt.with_for_update()
    result: dict[int, list[StaffAdvance]] = defaultdict(list)
    for a in db.scalars(stmt) if ids else []:
        result[a.staff_id].append(a)
    return result


def _owed(advances: list[StaffAdvance]) -> int:
    return sum(a.amount - a.settled_amount for a in advances)


def _as_rules(advances: list[StaffAdvance]) -> list[rules.Advance]:
    return [rules.Advance(a.amount, a.settled_amount) for a in advances]


# --- runs -------------------------------------------------------------------------------------


def _on_staff(first: dt.date, last: dt.date) -> ColumnElement[bool]:
    return and_(
        or_(Staff.hire_date.is_(None), Staff.hire_date <= last),
        or_(Staff.status != StaffStatus.LEFT, Staff.left_on > first),
    )


def _month(db: Session, year: int, month: int) -> tuple[dt.date, dt.date]:
    try:
        return month_range(year, month, get_school_settings(db).calendar)
    except ValueError:
        raise ValidationFailed([{"field": "period_month", "code": "invalid"}]) from None


def _staff_for(db: Session, run: PayrollRun) -> list[Staff]:
    first, last = _month(db, run.period_year, run.period_month)
    return list(db.scalars(select(Staff).where(_on_staff(first, last)).order_by(Staff.id)))


def _new_items(db: Session, run: PayrollRun, staff: list[Staff]) -> None:
    owed = {sid: _owed(a) for sid, a in _advances(db, (s.id for s in staff)).items()}
    for s in staff:
        advance = min(owed.get(s.id, 0), s.base_salary)
        run.items.append(
            PayrollItem(
                staff_id=s.id,
                base_salary=s.base_salary,
                allowances=0,
                deductions=0,
                advance_deduction=advance,
                net_amount=rules.net(s.base_salary, 0, 0, advance),
            )
        )


def _runs() -> Any:
    return select(PayrollRun).options(
        selectinload(PayrollRun.finalizer),
        selectinload(PayrollRun.items).selectinload(PayrollItem.staff),
    )


def get_run(db: Session, run_id: int) -> PayrollRun:
    run: PayrollRun | None = db.scalars(_runs().where(PayrollRun.id == run_id)).one_or_none()
    if run is None:
        raise NotFound("Payroll run not found.")
    return run


def _totals(items: list[PayrollItem]) -> RunTotals:
    return RunTotals(
        staff=len(items),
        base_salary=sum(i.base_salary for i in items),
        allowances=sum(i.allowances for i in items),
        deductions=sum(i.deductions for i in items),
        advance_deduction=sum(i.advance_deduction for i in items),
        net_amount=sum(i.net_amount for i in items),
    )


def _summary(run: PayrollRun) -> dict[str, Any]:
    return {
        "id": run.id,
        "period_year": run.period_year,
        "period_month": run.period_month,
        "status": run.status,
        "finalized_by": run.finalizer.full_name if run.finalizer else None,
        "finalized_at": run.finalized_at,
        "paid_on": run.paid_on,
        "payment_method": run.payment_method,
        "totals": _totals(run.items),
    }


def run_summary(run: PayrollRun) -> RunSummary:
    return RunSummary.model_validate(_summary(run))


def run_read(db: Session, run: PayrollRun) -> RunRead:
    items = sorted(run.items, key=lambda i: (i.staff.first_name, i.staff.last_name or "", i.id))
    owed = {sid: _owed(a) for sid, a in _advances(db, (i.staff_id for i in items)).items()}
    return RunRead.model_validate(
        {
            **_summary(run),
            "items": [
                ItemRead(
                    id=i.id,
                    staff_id=i.staff_id,
                    staff_name=staff_name(i.staff),
                    staff_no=i.staff.staff_no,
                    staff_type=i.staff.staff_type.value,
                    base_salary=i.base_salary,
                    allowances=i.allowances,
                    deductions=i.deductions,
                    advance_deduction=i.advance_deduction,
                    net_amount=i.net_amount,
                    note=i.note,
                    advances_outstanding=owed.get(i.staff_id, 0),
                )
                for i in items
            ],
        }
    )


def list_runs(db: Session, params: PageParams) -> Page[RunSummary]:
    """Newest month first."""
    stmt = _runs().order_by(
        PayrollRun.period_year.desc(), PayrollRun.period_month.desc(), PayrollRun.id.desc()
    )
    return paginate(db, stmt, params).map(run_summary)


def create_run(db: Session, *, actor: User, data: RunCreate) -> PayrollRun:
    _month(db, data.period_year, data.period_month)
    exists = db.scalar(
        select(PayrollRun.id).where(
            PayrollRun.period_year == data.period_year,
            PayrollRun.period_month == data.period_month,
        )
    )
    if exists is not None:
        raise Conflict(
            "There is already a payroll run for this month.",
            code="duplicate",
            details={"payroll_run_id": exists},
        )
    run = PayrollRun(
        period_year=data.period_year, period_month=data.period_month, status=PayrollStatus.DRAFT
    )
    db.add(run)
    _new_items(db, run, _staff_for(db, run))
    db.flush()
    audit.record(
        db,
        actor,
        AuditAction.GENERATE,
        "payroll_run",
        run.id,
        f"Created payroll for {run.period_year}-{run.period_month:02d} ({len(run.items)} staff)",
        {"items": [None, len(run.items)], "net_amount": [None, _totals(run.items).net_amount]},
    )
    return get_run(db, run.id)


def _require_draft(run: PayrollRun) -> None:
    if run.status != PayrollStatus.DRAFT:
        raise Conflict(
            "This payroll run is final; an admin must reopen it first.", code="payroll_locked"
        )


def update_item(
    db: Session, *, actor: User, run: PayrollRun, item_id: int, changes: ItemUpdate
) -> PayrollRun:
    item = next((i for i in run.items if i.id == item_id), None)
    if item is None:
        raise NotFound("Payroll item not found.")
    _require_draft(run)
    values = changes.model_dump(exclude_unset=True)
    for required in ("allowances", "deductions", "advance_deduction"):
        if required in values and values[required] is None:
            raise ValidationFailed([{"field": required, "code": "required"}])
    before = audit.snapshot(item, ITEM_FIELDS)
    allowances = values.get("allowances", item.allowances)
    deductions = values.get("deductions", item.deductions)
    advance = values.get("advance_deduction", item.advance_deduction)
    if advance > _owed(_advances(db, [item.staff_id])[item.staff_id]):
        raise ValidationFailed([{"field": "advance_deduction", "code": "exceeds_outstanding"}])
    net = rules.net(item.base_salary, allowances, deductions, advance)
    if net < 0:
        raise ValidationFailed([{"field": "net_amount", "code": "negative_net"}])
    item.allowances, item.deductions, item.advance_deduction = allowances, deductions, advance
    item.net_amount = net
    if "note" in values:
        item.note = values["note"]
    db.flush()
    changed = audit.diff(before, audit.snapshot(item, ITEM_FIELDS))
    if changed:
        audit.record(
            db,
            actor,
            AuditAction.UPDATE,
            "payroll_item",
            item.id,
            f"Updated payroll of {staff_name(item.staff)} for "
            f"{run.period_year}-{run.period_month:02d}",
            changed,
        )
    return run


def refresh(db: Session, *, actor: User, run: PayrollRun) -> tuple[int, int]:
    """Draft only: add staff now on the staff for the month, drop those who are not. Other
    items are left as they are."""
    _require_draft(run)
    staff = _staff_for(db, run)
    wanted = {s.id for s in staff}
    have = {i.staff_id for i in run.items}
    removed = [i for i in run.items if i.staff_id not in wanted]
    for item in removed:
        run.items.remove(item)
    _new_items(db, run, [s for s in staff if s.id not in have])
    added = len(wanted - have)
    db.flush()
    if added or removed:
        audit.record(
            db,
            actor,
            AuditAction.UPDATE,
            "payroll_run",
            run.id,
            f"Refreshed payroll for {run.period_year}-{run.period_month:02d}: "
            f"{added} added, {len(removed)} removed",
            {"items": [len(have), len(wanted)]},
        )
    return added, len(removed)


def finalize(db: Session, *, actor: User, run: PayrollRun) -> PayrollRun:
    if run.status != PayrollStatus.DRAFT:
        raise Conflict("Only a draft payroll run can be finalised.", code="invalid_transition")
    deducting = [i for i in run.items if i.advance_deduction > 0]
    advances = _advances(db, (i.staff_id for i in deducting), lock=True)
    short = [
        {
            "staff_id": i.staff_id,
            "name": staff_name(i.staff),
            "outstanding": _owed(advances[i.staff_id]),
        }
        for i in deducting
        if i.advance_deduction > _owed(advances[i.staff_id])
    ]
    if short:
        raise Conflict(
            "Some advance deductions are more than the staff member still owes.",
            code="exceeds_outstanding",
            details={"items": short},
        )
    for item in deducting:
        mine = advances[item.staff_id]
        for advance, settled in zip(
            mine, rules.settle(_as_rules(mine), item.advance_deduction), strict=True
        ):
            advance.settled_amount = settled
    run.status = PayrollStatus.FINALIZED
    run.finalized_by = actor.id
    run.finalized_at = clock.now_utc()
    db.flush()
    audit.record(
        db,
        actor,
        AuditAction.FINALIZE,
        "payroll_run",
        run.id,
        f"Finalised payroll for {run.period_year}-{run.period_month:02d}",
        {
            "status": [PayrollStatus.DRAFT.value, PayrollStatus.FINALIZED.value],
            "advance_deduction": [None, sum(i.advance_deduction for i in deducting)],
        },
    )
    db.expire(run, ["finalizer"])
    return run


def reopen(db: Session, *, actor: User, run: PayrollRun) -> PayrollRun:
    """Admins only, and only before the run is paid; gives back the settled advances."""
    if Role.ADMIN not in actor.roles:
        raise Forbidden("Only an admin can reopen a payroll run.", code="forbidden")
    if run.status != PayrollStatus.FINALIZED:
        raise Conflict(
            "Only a finalised payroll run that is not paid can be reopened.",
            code="invalid_transition",
        )
    deducting = [i for i in run.items if i.advance_deduction > 0]
    advances = _advances(db, (i.staff_id for i in deducting), lock=True)
    for item in deducting:
        mine = advances[item.staff_id]
        for advance, settled in zip(
            mine, rules.unsettle(_as_rules(mine), item.advance_deduction), strict=True
        ):
            advance.settled_amount = settled
    run.status = PayrollStatus.DRAFT
    run.finalized_by = None
    run.finalized_at = None
    db.flush()
    audit.record(
        db,
        actor,
        AuditAction.UNLOCK,
        "payroll_run",
        run.id,
        f"Reopened payroll for {run.period_year}-{run.period_month:02d}",
        {"status": [PayrollStatus.FINALIZED.value, PayrollStatus.DRAFT.value]},
    )
    db.expire(run, ["finalizer"])
    return run


def pay(db: Session, *, actor: User, run: PayrollRun, data: RunPay) -> PayrollRun:
    if run.status != PayrollStatus.FINALIZED:
        raise Conflict("Only a finalised payroll run can be paid.", code="invalid_transition")
    run.status = PayrollStatus.PAID
    run.paid_on = data.paid_on
    run.payment_method = data.payment_method
    db.flush()
    audit.record(
        db,
        actor,
        AuditAction.UPDATE,
        "payroll_run",
        run.id,
        f"Paid payroll for {run.period_year}-{run.period_month:02d}",
        {
            "status": [PayrollStatus.FINALIZED.value, PayrollStatus.PAID.value],
            "paid_on": [None, data.paid_on],
            "payment_method": [None, data.payment_method.value],
        },
    )
    return run


def refresh_result(db: Session, run: PayrollRun, added: int, removed: int) -> RefreshResult:
    return RefreshResult(added=added, removed=removed, run=run_read(db, run))
