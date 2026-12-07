"""Expense categories and expenses (FR-EXP-1…3). Everything needs `expenses:manage`."""

import datetime as dt
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response, status

from app.core.db import DbSession
from app.core.pagination import Page, Pagination
from app.core.permissions import Permission, require
from app.modules.expenses import service
from app.modules.expenses.models import ExpenseStatus
from app.modules.expenses.schemas import (
    CategoryCreate,
    CategoryRead,
    CategoryUpdate,
    ExpenseCreate,
    ExpenseRead,
    ExpenseUpdate,
    ExpenseVoid,
)
from app.modules.users.models import User

router = APIRouter(tags=["expenses"])

Manager = Annotated[User, Depends(require(Permission.EXPENSES_MANAGE))]
Id = Annotated[int, Path(ge=1)]


# --- categories -------------------------------------------------------------------------------


@router.get("/expense-categories", response_model=Page[CategoryRead])
def list_categories(
    _: Manager, db: DbSession, params: Pagination, active: bool | None = None
) -> Page[CategoryRead]:
    """By name; `active` filters."""
    return service.list_categories(db, params, active=active)


@router.post(
    "/expense-categories", response_model=CategoryRead, status_code=status.HTTP_201_CREATED
)
def create_category(body: CategoryCreate, actor: Manager, db: DbSession) -> CategoryRead:
    return CategoryRead.model_validate(service.create_category(db, actor=actor, data=body))


@router.get("/expense-categories/{category_id}", response_model=CategoryRead)
def read_category(category_id: Id, _: Manager, db: DbSession) -> CategoryRead:
    return CategoryRead.model_validate(service.get_category(db, category_id))


@router.patch("/expense-categories/{category_id}", response_model=CategoryRead)
def update_category(
    category_id: Id, body: CategoryUpdate, actor: Manager, db: DbSession
) -> CategoryRead:
    category = service.update_category(
        db, actor=actor, category=service.get_category(db, category_id), changes=body
    )
    return CategoryRead.model_validate(category)


@router.delete(
    "/expense-categories/{category_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def delete_category(category_id: Id, actor: Manager, db: DbSession) -> Response:
    """409 `has_dependents` when an expense uses it: deactivate it instead."""
    service.delete_category(db, actor=actor, category=service.get_category(db, category_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- expenses ---------------------------------------------------------------------------------


@router.get("/expenses", response_model=Page[ExpenseRead])
def list_expenses(
    actor: Manager,
    db: DbSession,
    params: Pagination,
    date_from: dt.date | None = None,
    date_to: dt.date | None = None,
    category_id: Annotated[int | None, Query(ge=1)] = None,
    status: ExpenseStatus | None = None,
) -> Page[ExpenseRead]:
    """Newest expense date first."""
    page = service.list_expenses(
        db,
        params,
        date_from=date_from,
        date_to=date_to,
        category_id=category_id,
        status=status,
    )
    return page.map(lambda e: service.expense_read(e, actor))


@router.post("/expenses", response_model=ExpenseRead, status_code=status.HTTP_201_CREATED)
def create_expense(body: ExpenseCreate, actor: Manager, db: DbSession) -> ExpenseRead:
    return service.expense_read(service.create_expense(db, actor=actor, data=body), actor)


@router.get("/expenses/{expense_id}", response_model=ExpenseRead)
def read_expense(expense_id: Id, actor: Manager, db: DbSession) -> ExpenseRead:
    return service.expense_read(service.get_expense(db, expense_id), actor)


@router.patch("/expenses/{expense_id}", response_model=ExpenseRead)
def update_expense(
    expense_id: Id, body: ExpenseUpdate, actor: Manager, db: DbSession
) -> ExpenseRead:
    """Only by whoever entered it, on the day they entered it (403 `edit_window_closed`);
    afterwards void it and enter it again."""
    expense = service.update_expense(
        db, actor=actor, expense=service.get_expense(db, expense_id), changes=body
    )
    return service.expense_read(expense, actor)


@router.post("/expenses/{expense_id}/void", response_model=ExpenseRead)
def void_expense(expense_id: Id, body: ExpenseVoid, actor: Manager, db: DbSession) -> ExpenseRead:
    expense = service.void_expense(
        db, actor=actor, expense=service.get_expense(db, expense_id), reason=body.reason
    )
    return service.expense_read(expense, actor)
