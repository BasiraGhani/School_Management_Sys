"""/grade-levels, /shifts and /sections (FR-ACA-3…5).

Read: `academics:read`. Write: `academics:manage`.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response, status

from app.core.db import DbSession
from app.core.pagination import Page, Pagination, SortParam
from app.core.permissions import Permission, require
from app.modules.classes import service
from app.modules.classes.models import SectionGender
from app.modules.classes.schemas import (
    GradeLevelCreate,
    GradeLevelRead,
    GradeLevelUpdate,
    SectionCreate,
    SectionRead,
    SectionUpdate,
    ShiftCreate,
    ShiftRead,
    ShiftUpdate,
)
from app.modules.users.models import User

router = APIRouter()

Reader = Annotated[User, Depends(require(Permission.ACADEMICS_READ))]
Manager = Annotated[User, Depends(require(Permission.ACADEMICS_MANAGE))]
Id = Annotated[int, Path(ge=1)]


# --- grade levels -----------------------------------------------------------------------------


@router.get("/grade-levels", response_model=Page[GradeLevelRead], tags=["grade levels"])
def list_grades(_: Reader, db: DbSession, params: Pagination) -> Page[GradeLevelRead]:
    """In level order."""
    return service.list_grades(db, params)


@router.post(
    "/grade-levels",
    response_model=GradeLevelRead,
    status_code=status.HTTP_201_CREATED,
    tags=["grade levels"],
)
def create_grade(body: GradeLevelCreate, actor: Manager, db: DbSession) -> GradeLevelRead:
    return GradeLevelRead.model_validate(service.create_grade(db, actor=actor, data=body))


@router.get("/grade-levels/{grade_id}", response_model=GradeLevelRead, tags=["grade levels"])
def read_grade(grade_id: Id, _: Reader, db: DbSession) -> GradeLevelRead:
    return GradeLevelRead.model_validate(service.get_grade(db, grade_id))


@router.patch("/grade-levels/{grade_id}", response_model=GradeLevelRead, tags=["grade levels"])
def update_grade(
    grade_id: Id, body: GradeLevelUpdate, actor: Manager, db: DbSession
) -> GradeLevelRead:
    grade = service.update_grade(
        db, actor=actor, grade=service.get_grade(db, grade_id), changes=body
    )
    return GradeLevelRead.model_validate(grade)


@router.delete(
    "/grade-levels/{grade_id}",
    tags=["grade levels"],
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def delete_grade(grade_id: Id, actor: Manager, db: DbSession) -> Response:
    service.delete_grade(db, actor=actor, grade=service.get_grade(db, grade_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- shifts -----------------------------------------------------------------------------------


@router.get("/shifts", response_model=Page[ShiftRead], tags=["shifts"])
def list_shifts(_: Reader, db: DbSession, params: Pagination) -> Page[ShiftRead]:
    """By start time."""
    return service.list_shifts(db, params)


@router.post(
    "/shifts", response_model=ShiftRead, status_code=status.HTTP_201_CREATED, tags=["shifts"]
)
def create_shift(body: ShiftCreate, actor: Manager, db: DbSession) -> ShiftRead:
    return ShiftRead.model_validate(service.create_shift(db, actor=actor, data=body))


@router.get("/shifts/{shift_id}", response_model=ShiftRead, tags=["shifts"])
def read_shift(shift_id: Id, _: Reader, db: DbSession) -> ShiftRead:
    return ShiftRead.model_validate(service.get_shift(db, shift_id))


@router.patch("/shifts/{shift_id}", response_model=ShiftRead, tags=["shifts"])
def update_shift(shift_id: Id, body: ShiftUpdate, actor: Manager, db: DbSession) -> ShiftRead:
    shift = service.update_shift(
        db, actor=actor, shift=service.get_shift(db, shift_id), changes=body
    )
    return ShiftRead.model_validate(shift)


@router.delete(
    "/shifts/{shift_id}",
    tags=["shifts"],
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def delete_shift(shift_id: Id, actor: Manager, db: DbSession) -> Response:
    service.delete_shift(db, actor=actor, shift=service.get_shift(db, shift_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- sections ---------------------------------------------------------------------------------


@router.get("/sections", response_model=Page[SectionRead], tags=["sections"])
def list_sections(
    _: Reader,
    db: DbSession,
    params: Pagination,
    academic_year_id: Annotated[int | None, Query(ge=1)] = None,
    grade_level_id: Annotated[int | None, Query(ge=1)] = None,
    shift_id: Annotated[int | None, Query(ge=1)] = None,
    gender: SectionGender | None = None,
    sort: SortParam = None,
) -> Page[SectionRead]:
    """By grade, then name; sortable by `grade` or `name`."""
    return service.list_sections(
        db,
        params,
        academic_year_id=academic_year_id,
        grade_level_id=grade_level_id,
        shift_id=shift_id,
        gender=gender,
        sort=sort,
    )


@router.post(
    "/sections", response_model=SectionRead, status_code=status.HTTP_201_CREATED, tags=["sections"]
)
def create_section(body: SectionCreate, actor: Manager, db: DbSession) -> SectionRead:
    """Refused in a closed year (409 `year_closed`)."""
    return service.section_read(db, service.create_section(db, actor=actor, data=body))


@router.get("/sections/{section_id}", response_model=SectionRead, tags=["sections"])
def read_section(section_id: Id, _: Reader, db: DbSession) -> SectionRead:
    return service.section_read(db, service.get_section(db, section_id))


@router.patch("/sections/{section_id}", response_model=SectionRead, tags=["sections"])
def update_section(
    section_id: Id, body: SectionUpdate, actor: Manager, db: DbSession
) -> SectionRead:
    """Refused in a closed year (409 `year_closed`)."""
    section = service.update_section(
        db, actor=actor, section=service.get_section(db, section_id), changes=body
    )
    return service.section_read(db, section)


@router.delete(
    "/sections/{section_id}",
    tags=["sections"],
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def delete_section(section_id: Id, actor: Manager, db: DbSession) -> Response:
    service.delete_section(db, actor=actor, section=service.get_section(db, section_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
