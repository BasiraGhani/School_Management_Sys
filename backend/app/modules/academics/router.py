"""/academic-years and their terms (FR-ACA-1, FR-ACA-2).

Read: `academics:read`. Write: `academics:manage`. Close and reopen are admin only: they need
`academics:manage` and `settings:manage`, which only the admin role has (see D-034).
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Response, status

from app.core.db import DbSession
from app.core.pagination import Page, Pagination, SortParam
from app.core.permissions import Permission, require
from app.modules.academics import service
from app.modules.academics.models import YearStatus
from app.modules.academics.schemas import (
    TermCreate,
    TermRead,
    TermUpdate,
    YearCreate,
    YearRead,
    YearUpdate,
)
from app.modules.users.models import User

router = APIRouter(prefix="/academic-years", tags=["academic years"])

Reader = Annotated[User, Depends(require(Permission.ACADEMICS_READ))]
Manager = Annotated[User, Depends(require(Permission.ACADEMICS_MANAGE))]
Closer = Annotated[User, Depends(require(Permission.ACADEMICS_MANAGE, Permission.SETTINGS_MANAGE))]
YearId = Annotated[int, Path(ge=1)]
TermId = Annotated[int, Path(ge=1)]


@router.get("", response_model=Page[YearRead])
def list_years(
    _: Reader,
    db: DbSession,
    params: Pagination,
    status: YearStatus | None = None,
    is_current: bool | None = None,
    sort: SortParam = None,
) -> Page[YearRead]:
    """Newest first by default; sortable by name or start_date."""
    return service.list_years(db, params, status=status, is_current=is_current, sort=sort)


@router.post("", response_model=YearRead, status_code=status.HTTP_201_CREATED)
def create_year(body: YearCreate, actor: Manager, db: DbSession) -> YearRead:
    """The first year created becomes the current year."""
    return YearRead.model_validate(service.create_year(db, actor=actor, data=body))


@router.get("/{year_id}", response_model=YearRead)
def read_year(year_id: YearId, _: Reader, db: DbSession) -> YearRead:
    return YearRead.model_validate(service.get_year(db, year_id))


@router.patch("/{year_id}", response_model=YearRead)
def update_year(year_id: YearId, body: YearUpdate, actor: Manager, db: DbSession) -> YearRead:
    year = service.update_year(db, actor=actor, year=service.get_year(db, year_id), changes=body)
    return YearRead.model_validate(year)


@router.delete("/{year_id}", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
def delete_year(year_id: YearId, actor: Manager, db: DbSession) -> Response:
    service.delete_year(db, actor=actor, year=service.get_year(db, year_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{year_id}/set-current", response_model=YearRead)
def set_current(year_id: YearId, actor: Manager, db: DbSession) -> YearRead:
    """Make this the current year (the previous current year stays as it is)."""
    return YearRead.model_validate(
        service.set_current(db, actor=actor, year=service.get_year(db, year_id))
    )


@router.post("/{year_id}/close", response_model=YearRead)
def close_year(year_id: YearId, actor: Closer, db: DbSession) -> YearRead:
    """Admin only. A closed year and its terms can no longer be changed."""
    return YearRead.model_validate(
        service.close_year(db, actor=actor, year=service.get_year(db, year_id))
    )


@router.post("/{year_id}/reopen", response_model=YearRead)
def reopen_year(year_id: YearId, actor: Closer, db: DbSession) -> YearRead:
    """Admin only."""
    return YearRead.model_validate(
        service.reopen_year(db, actor=actor, year=service.get_year(db, year_id))
    )


# --- terms ------------------------------------------------------------------------------------


@router.get("/{year_id}/terms", response_model=Page[TermRead])
def list_terms(year_id: YearId, _: Reader, db: DbSession, params: Pagination) -> Page[TermRead]:
    """In term order."""
    return service.list_terms(db, service.get_year(db, year_id), params)


@router.post("/{year_id}/terms", response_model=TermRead, status_code=status.HTTP_201_CREATED)
def create_term(year_id: YearId, body: TermCreate, actor: Manager, db: DbSession) -> TermRead:
    year = service.get_year(db, year_id)
    return TermRead.model_validate(service.create_term(db, actor=actor, year=year, data=body))


@router.get("/{year_id}/terms/{term_id}", response_model=TermRead)
def read_term(year_id: YearId, term_id: TermId, _: Reader, db: DbSession) -> TermRead:
    return TermRead.model_validate(service.get_term(db, service.get_year(db, year_id), term_id))


@router.patch("/{year_id}/terms/{term_id}", response_model=TermRead)
def update_term(
    year_id: YearId, term_id: TermId, body: TermUpdate, actor: Manager, db: DbSession
) -> TermRead:
    year = service.get_year(db, year_id)
    term = service.update_term(
        db, actor=actor, year=year, term=service.get_term(db, year, term_id), changes=body
    )
    return TermRead.model_validate(term)


@router.delete(
    "/{year_id}/terms/{term_id}", status_code=status.HTTP_204_NO_CONTENT, response_class=Response
)
def delete_term(year_id: YearId, term_id: TermId, actor: Manager, db: DbSession) -> Response:
    year = service.get_year(db, year_id)
    service.delete_term(db, actor=actor, year=year, term=service.get_term(db, year, term_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
