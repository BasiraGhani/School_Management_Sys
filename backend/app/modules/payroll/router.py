"""Salary advances and payroll runs (FR-PRL-1…3). Everything needs `payroll:manage`; reopening a
run also needs the admin role."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status

from app.core.db import DbSession
from app.core.pagination import Page, Pagination
from app.core.permissions import Permission, require
from app.modules.payroll import service
from app.modules.payroll.schemas import (
    AdvanceCreate,
    AdvanceRead,
    ItemUpdate,
    RefreshResult,
    RunCreate,
    RunPay,
    RunRead,
    RunSummary,
)
from app.modules.users.models import User

router = APIRouter(tags=["payroll"])

Manager = Annotated[User, Depends(require(Permission.PAYROLL_MANAGE))]
Id = Annotated[int, Path(ge=1)]


# --- advances ---------------------------------------------------------------------------------


@router.get("/staff/{staff_id}/advances", response_model=Page[AdvanceRead])
def list_staff_advances(
    staff_id: Id, _: Manager, db: DbSession, params: Pagination
) -> Page[AdvanceRead]:
    """Newest first."""
    service.get_staff(db, staff_id)
    return service.list_advances(db, params, staff_id=staff_id, outstanding=None)


@router.post(
    "/staff/{staff_id}/advances", response_model=AdvanceRead, status_code=status.HTTP_201_CREATED
)
def create_advance(staff_id: Id, body: AdvanceCreate, actor: Manager, db: DbSession) -> AdvanceRead:
    return service.create_advance(db, actor=actor, staff=service.get_staff(db, staff_id), data=body)


@router.get("/staff-advances", response_model=Page[AdvanceRead])
def list_advances(
    _: Manager,
    db: DbSession,
    params: Pagination,
    outstanding: bool | None = None,
    staff_id: Annotated[int | None, Query(ge=1)] = None,
) -> Page[AdvanceRead]:
    """Newest first. `outstanding=true`: only advances not yet fully settled."""
    return service.list_advances(db, params, staff_id=staff_id, outstanding=outstanding)


# --- runs -------------------------------------------------------------------------------------


@router.post("/payroll-runs", response_model=RunRead, status_code=status.HTTP_201_CREATED)
def create_run(body: RunCreate, actor: Manager, db: DbSession) -> RunRead:
    """A draft run with an item for everyone on the staff during the month."""
    return service.run_read(db, service.create_run(db, actor=actor, data=body))


@router.get("/payroll-runs", response_model=Page[RunSummary])
def list_runs(_: Manager, db: DbSession, params: Pagination) -> Page[RunSummary]:
    """Newest month first."""
    return service.list_runs(db, params)


@router.get("/payroll-runs/{run_id}", response_model=RunRead)
def read_run(run_id: Id, _: Manager, db: DbSession) -> RunRead:
    return service.run_read(db, service.get_run(db, run_id))


@router.patch("/payroll-runs/{run_id}/items/{item_id}", response_model=RunRead)
def update_item(
    run_id: Id, item_id: Id, body: ItemUpdate, actor: Manager, db: DbSession
) -> RunRead:
    """Draft runs only (409 `payroll_locked`)."""
    run = service.update_item(
        db, actor=actor, run=service.get_run(db, run_id), item_id=item_id, changes=body
    )
    return service.run_read(db, run)


@router.post("/payroll-runs/{run_id}/refresh", response_model=RefreshResult)
def refresh(run_id: Id, actor: Manager, db: DbSession) -> RefreshResult:
    """Draft runs only: add staff now on the staff for the month, drop those who are not."""
    run = service.get_run(db, run_id)
    added, removed = service.refresh(db, actor=actor, run=run)
    return service.refresh_result(db, run, added, removed)


@router.post("/payroll-runs/{run_id}/finalize", response_model=RunRead)
def finalize(run_id: Id, actor: Manager, db: DbSession) -> RunRead:
    """Locks the run and settles the advance deductions."""
    run = service.finalize(db, actor=actor, run=service.get_run(db, run_id))
    return service.run_read(db, run)


@router.post("/payroll-runs/{run_id}/pay", response_model=RunRead)
def pay(run_id: Id, body: RunPay, actor: Manager, db: DbSession) -> RunRead:
    run = service.pay(db, actor=actor, run=service.get_run(db, run_id), data=body)
    return service.run_read(db, run)


@router.post("/payroll-runs/{run_id}/reopen", response_model=RunRead)
def reopen(run_id: Id, actor: Manager, db: DbSession) -> RunRead:
    """Admins only, before the run is paid; the settled advances are given back."""
    run = service.reopen(db, actor=actor, run=service.get_run(db, run_id))
    return service.run_read(db, run)
