"""Expense categories and expenses (FR-EXP-1…3). Services never commit.

A category that an expense uses cannot be deleted (409 `has_dependents`): deactivate it, and it
is no longer offered for new expenses. An expense may be edited only by the user who entered it
and only on the day they entered it (in the school's time zone); after that it is corrected by
voiding it and entering it again (403 `edit_window_closed`). A void needs a reason and keeps the
row.
"""

import datetime as dt
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import Select, select
from sqlalchemy.orm import Session, selectinload

from app.core import audit, clock
from app.core.audit import AuditAction
from app.core.db import delete_or_conflict
from app.core.errors import Conflict, Forbidden, NotFound, ValidationFailed
from app.core.pagination import Page, PageParams, paginate
from app.modules.expenses.models import Expense, ExpenseCategory, ExpenseStatus
from app.modules.expenses.schemas import (
    CategoryCreate,
    CategoryRead,
    CategoryUpdate,
    ExpenseCreate,
    ExpenseRead,
    ExpenseUpdate,
)
from app.modules.users.models import User

CATEGORY_FIELDS = ("name", "is_active")
EXPENSE_FIELDS = (
    "expense_date",
    "category_id",
    "amount",
    "payee",
    "description",
    "reference",
    "status",
)

# --- categories -------------------------------------------------------------------------------


def get_category(db: Session, category_id: int) -> ExpenseCategory:
    category = db.get(ExpenseCategory, category_id)
    if category is None:
        raise NotFound("Expense category not found.")
    return category


def list_categories(db: Session, params: PageParams, *, active: bool | None) -> Page[CategoryRead]:
    """By name."""
    stmt = select(ExpenseCategory)
    if active is not None:
        stmt = stmt.where(ExpenseCategory.is_active.is_(active))
    stmt = stmt.order_by(ExpenseCategory.name, ExpenseCategory.id)
    return paginate(db, stmt, params).map(CategoryRead.model_validate)


def _check_name(db: Session, name: str, exclude_id: int | None = None) -> None:
    stmt = select(ExpenseCategory.id).where(ExpenseCategory.name == name)
    if exclude_id is not None:
        stmt = stmt.where(ExpenseCategory.id != exclude_id)
    if db.scalars(stmt).first() is not None:
        raise Conflict(
            "Another category has this name.", code="duplicate", details={"field": "name"}
        )


def create_category(db: Session, *, actor: User, data: CategoryCreate) -> ExpenseCategory:
    _check_name(db, data.name)
    category = ExpenseCategory(name=data.name, is_active=True)
    db.add(category)
    db.flush()
    audit.record(
        db,
        actor,
        AuditAction.CREATE,
        "expense_category",
        category.id,
        f"Created expense category '{category.name}'",
        audit.diff({}, audit.snapshot(category, CATEGORY_FIELDS)),
    )
    return category


def update_category(
    db: Session, *, actor: User, category: ExpenseCategory, changes: CategoryUpdate
) -> ExpenseCategory:
    values = changes.model_dump(exclude_unset=True)
    for required in CATEGORY_FIELDS:
        if required in values and values[required] is None:
            raise ValidationFailed([{"field": required, "code": "required"}])
    if "name" in values:
        _check_name(db, values["name"], category.id)
    before = audit.snapshot(category, CATEGORY_FIELDS)
    for field, value in values.items():
        setattr(category, field, value)
    db.flush()
    changed = audit.diff(before, audit.snapshot(category, CATEGORY_FIELDS))
    if changed:
        audit.record(
            db,
            actor,
            AuditAction.UPDATE,
            "expense_category",
            category.id,
            f"Updated expense category '{category.name}'",
            changed,
        )
    return category


def delete_category(db: Session, *, actor: User, category: ExpenseCategory) -> None:
    """409 `has_dependents` when an expense uses it: deactivate it instead."""
    snapshot = audit.snapshot(category, CATEGORY_FIELDS)
    category_id, name = category.id, category.name
    delete_or_conflict(db, category, "expense category")
    audit.record(
        db,
        actor,
        AuditAction.DELETE,
        "expense_category",
        category_id,
        f"Deleted expense category '{name}'",
        audit.diff(snapshot, {}),
    )


# --- expenses ---------------------------------------------------------------------------------


def _expenses() -> Select[Expense]:
    return select(Expense).options(
        selectinload(Expense.category),
        selectinload(Expense.creator),
        selectinload(Expense.voider),
    )


def get_expense(db: Session, expense_id: int) -> Expense:
    expense = db.scalars(_expenses().where(Expense.id == expense_id)).one_or_none()
    if expense is None:
        raise NotFound("Expense not found.")
    return expense


def _entry_day(expense: Expense) -> dt.date:
    return expense.created_at.astimezone(ZoneInfo(clock.school_timezone())).date()


def editable(expense: Expense, user: User) -> bool:
    return (
        expense.status == ExpenseStatus.VALID
        and expense.created_by == user.id
        and _entry_day(expense) == clock.today()
    )


def expense_read(expense: Expense, user: User) -> ExpenseRead:
    return ExpenseRead(
        id=expense.id,
        expense_date=expense.expense_date,
        category_id=expense.category_id,
        category_name=expense.category.name,
        amount=expense.amount,
        payee=expense.payee,
        description=expense.description,
        reference=expense.reference,
        status=expense.status,
        created_by=expense.creator.full_name,
        created_at=expense.created_at,
        editable=editable(expense, user),
        void_reason=expense.void_reason,
        voided_by=expense.voider.full_name if expense.voider else None,
    )


def _check_category(db: Session, category_id: int) -> None:
    category = db.get(ExpenseCategory, category_id)
    if category is None:
        raise ValidationFailed([{"field": "category_id", "code": "not_found"}])
    if not category.is_active:
        raise ValidationFailed([{"field": "category_id", "code": "inactive"}])


def list_expenses(
    db: Session,
    params: PageParams,
    *,
    date_from: dt.date | None,
    date_to: dt.date | None,
    category_id: int | None,
    status: ExpenseStatus | None,
) -> Page[Expense]:
    """Newest expense date first."""
    stmt = _expenses()
    if date_from is not None:
        stmt = stmt.where(Expense.expense_date >= date_from)
    if date_to is not None:
        stmt = stmt.where(Expense.expense_date <= date_to)
    if category_id is not None:
        stmt = stmt.where(Expense.category_id == category_id)
    if status is not None:
        stmt = stmt.where(Expense.status == status)
    stmt = stmt.order_by(Expense.expense_date.desc(), Expense.id.desc())
    return paginate(db, stmt, params)


def create_expense(db: Session, *, actor: User, data: ExpenseCreate) -> Expense:
    _check_category(db, data.category_id)
    expense = Expense(**data.model_dump(), status=ExpenseStatus.VALID, created_by=actor.id)
    db.add(expense)
    db.flush()
    audit.record(
        db,
        actor,
        AuditAction.CREATE,
        "expense",
        expense.id,
        f"Recorded expense of {expense.amount}: {expense.description}",
        audit.diff({}, audit.snapshot(expense, EXPENSE_FIELDS)),
    )
    return get_expense(db, expense.id)


def update_expense(
    db: Session, *, actor: User, expense: Expense, changes: ExpenseUpdate
) -> Expense:
    if expense.status == ExpenseStatus.VOID:
        raise Conflict("This expense is void.", code="invalid_transition")
    if expense.created_by != actor.id:
        raise Forbidden(
            "Only the person who entered this expense can edit it; void it and enter it again.",
            code="edit_window_closed",
        )
    if _entry_day(expense) != clock.today():
        raise Forbidden(
            "An expense can only be edited on the day it was entered; void it and enter it again.",
            code="edit_window_closed",
            details={"entered_on": _entry_day(expense).isoformat()},
        )
    values: dict[str, Any] = changes.model_dump(exclude_unset=True)
    for required in ("expense_date", "category_id", "amount", "description"):
        if required in values and values[required] is None:
            raise ValidationFailed([{"field": required, "code": "required"}])
    if values.get("category_id", expense.category_id) != expense.category_id:
        _check_category(db, values["category_id"])
    before = audit.snapshot(expense, EXPENSE_FIELDS)
    for field, value in values.items():
        setattr(expense, field, value)
    db.flush()
    changed = audit.diff(before, audit.snapshot(expense, EXPENSE_FIELDS))
    if changed:
        audit.record(
            db,
            actor,
            AuditAction.UPDATE,
            "expense",
            expense.id,
            f"Updated expense of {expense.amount}: {expense.description}",
            changed,
        )
    db.expire(expense, ["category"])
    return get_expense(db, expense.id)


def void_expense(db: Session, *, actor: User, expense: Expense, reason: str) -> Expense:
    if expense.status == ExpenseStatus.VOID:
        raise Conflict("This expense is void already.", code="invalid_transition")
    expense.status = ExpenseStatus.VOID
    expense.void_reason = reason
    expense.voided_by = actor.id
    db.flush()
    audit.record(
        db,
        actor,
        AuditAction.VOID,
        "expense",
        expense.id,
        f"Voided expense of {expense.amount}: {reason}",
        {"status": [ExpenseStatus.VALID.value, ExpenseStatus.VOID.value], "reason": [None, reason]},
    )
    db.expire(expense, ["voider"])
    return get_expense(db, expense.id)
