"""/periods, section and staff timetables, /me/timetable (FR-TCH-3…5).

Read: `timetable:read`; change: `timetable:manage`. `/me/timetable` is for any signed-in user.
"""

from typing import Annotated

from fastapi import APIRouter, Body, Depends, Path, Query, Response, status

from app.core.db import DbSession
from app.core.pagination import Page, Pagination
from app.core.permissions import Permission, require
from app.modules.auth.dependencies import CurrentUser
from app.modules.classes.service import get_section
from app.modules.timetable import service
from app.modules.timetable.schemas import (
    EntryItem,
    EntryRead,
    PeriodCreate,
    PeriodRead,
    PeriodUpdate,
)
from app.modules.users.models import User

router = APIRouter(tags=["timetable"])

Reader = Annotated[User, Depends(require(Permission.TIMETABLE_READ))]
Manager = Annotated[User, Depends(require(Permission.TIMETABLE_MANAGE))]
Id = Annotated[int, Path(ge=1)]
YearQuery = Annotated[int | None, Query(ge=1, description="Default: the current year")]


@router.get("/periods", response_model=Page[PeriodRead])
def list_periods(
    _: Reader,
    db: DbSession,
    params: Pagination,
    shift_id: Annotated[int | None, Query(ge=1)] = None,
) -> Page[PeriodRead]:
    """In order. With `shift_id`: that shift's periods and those for every shift."""
    return service.list_periods(db, params, shift_id=shift_id)


@router.post("/periods", response_model=PeriodRead, status_code=status.HTTP_201_CREATED)
def create_period(body: PeriodCreate, actor: Manager, db: DbSession) -> PeriodRead:
    """409 `date_overlap` when the times overlap another period of the same shift."""
    return PeriodRead.model_validate(service.create_period(db, actor=actor, data=body))


@router.get("/periods/{period_id}", response_model=PeriodRead)
def read_period(period_id: Id, _: Reader, db: DbSession) -> PeriodRead:
    return PeriodRead.model_validate(service.get_period(db, period_id))


@router.patch("/periods/{period_id}", response_model=PeriodRead)
def update_period(period_id: Id, body: PeriodUpdate, actor: Manager, db: DbSession) -> PeriodRead:
    period = service.update_period(
        db, actor=actor, period=service.get_period(db, period_id), changes=body
    )
    return PeriodRead.model_validate(period)


@router.delete(
    "/periods/{period_id}", status_code=status.HTTP_204_NO_CONTENT, response_class=Response
)
def delete_period(period_id: Id, actor: Manager, db: DbSession) -> Response:
    """409 `has_dependents` while lessons are planned in it."""
    service.delete_period(db, actor=actor, period=service.get_period(db, period_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/sections/{section_id}/timetable", response_model=Page[EntryRead])
def section_timetable(
    section_id: Id, _: Reader, db: DbSession, params: Pagination
) -> Page[EntryRead]:
    """The section's week, by day and period."""
    return service.section_timetable(db, get_section(db, section_id), params)


@router.put("/sections/{section_id}/timetable", response_model=list[EntryRead])
def replace_timetable(
    section_id: Id,
    items: Annotated[list[EntryItem], Body(max_length=100)],
    actor: Manager,
    db: DbSession,
) -> list[EntryRead]:
    """Replace the whole week. Field errors per item (`day_off`, `break_period`,
    `other_shift`, `not_in_curriculum`, `no_teacher`, `duplicate`); a teacher clash is 409
    `timetable_conflict` with `details.conflicts`. Nothing changes on any error."""
    return service.replace_timetable(
        db, actor=actor, section=get_section(db, section_id), items=items
    )


@router.get("/staff/{staff_id}/timetable", response_model=Page[EntryRead])
def staff_timetable(
    staff_id: Id, _: Reader, db: DbSession, params: Pagination, academic_year_id: YearQuery = None
) -> Page[EntryRead]:
    """A teacher's week across sections."""
    staff = service.get_staff(db, staff_id)
    return service.staff_timetable(db, staff.id, academic_year_id, params)


@router.get("/me/timetable", response_model=Page[EntryRead])
def my_timetable(
    user: CurrentUser, db: DbSession, params: Pagination, academic_year_id: YearQuery = None
) -> Page[EntryRead]:
    """The signed-in user's week; empty without a staff record."""
    return service.my_timetable(db, user, academic_year_id, params)
