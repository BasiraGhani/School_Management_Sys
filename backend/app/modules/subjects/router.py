"""/subjects and /grade-levels/{id}/subjects (FR-ACA-6, FR-ACA-7).

Read: `academics:read`. Write: `academics:manage`.
"""

from typing import Annotated

from fastapi import APIRouter, Body, Depends, Path, Query, Response, status

from app.core.db import DbSession
from app.core.pagination import Page, Pagination, SortParam
from app.core.permissions import Permission, require
from app.modules.classes.service import get_grade
from app.modules.subjects import service
from app.modules.subjects.schemas import (
    CurriculumItem,
    CurriculumItemRead,
    SubjectCreate,
    SubjectRead,
    SubjectUpdate,
)
from app.modules.users.models import User

router = APIRouter()

Reader = Annotated[User, Depends(require(Permission.ACADEMICS_READ))]
Manager = Annotated[User, Depends(require(Permission.ACADEMICS_MANAGE))]
Id = Annotated[int, Path(ge=1)]


@router.get("/subjects", response_model=Page[SubjectRead], tags=["subjects"])
def list_subjects(
    _: Reader,
    db: DbSession,
    params: Pagination,
    q: Annotated[str | None, Query(max_length=100, description="Name or code contains")] = None,
    is_active: bool | None = None,
    sort: SortParam = None,
) -> Page[SubjectRead]:
    """By name by default; sortable by name or code."""
    return service.list_subjects(db, params, q=q, is_active=is_active, sort=sort)


@router.post(
    "/subjects", response_model=SubjectRead, status_code=status.HTTP_201_CREATED, tags=["subjects"]
)
def create_subject(body: SubjectCreate, actor: Manager, db: DbSession) -> SubjectRead:
    """The code is stored in upper case and is unique regardless of case."""
    return SubjectRead.model_validate(service.create_subject(db, actor=actor, data=body))


@router.get("/subjects/{subject_id}", response_model=SubjectRead, tags=["subjects"])
def read_subject(subject_id: Id, _: Reader, db: DbSession) -> SubjectRead:
    return SubjectRead.model_validate(service.get_subject(db, subject_id))


@router.patch("/subjects/{subject_id}", response_model=SubjectRead, tags=["subjects"])
def update_subject(
    subject_id: Id, body: SubjectUpdate, actor: Manager, db: DbSession
) -> SubjectRead:
    subject = service.update_subject(
        db, actor=actor, subject=service.get_subject(db, subject_id), changes=body
    )
    return SubjectRead.model_validate(subject)


@router.post("/subjects/{subject_id}/activate", response_model=SubjectRead, tags=["subjects"])
def activate_subject(subject_id: Id, actor: Manager, db: DbSession) -> SubjectRead:
    subject = service.set_subject_active(
        db, actor=actor, subject=service.get_subject(db, subject_id), active=True
    )
    return SubjectRead.model_validate(subject)


@router.post("/subjects/{subject_id}/deactivate", response_model=SubjectRead, tags=["subjects"])
def deactivate_subject(subject_id: Id, actor: Manager, db: DbSession) -> SubjectRead:
    """Use instead of delete for a subject that is in use."""
    subject = service.set_subject_active(
        db, actor=actor, subject=service.get_subject(db, subject_id), active=False
    )
    return SubjectRead.model_validate(subject)


@router.delete(
    "/subjects/{subject_id}",
    tags=["subjects"],
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def delete_subject(subject_id: Id, actor: Manager, db: DbSession) -> Response:
    """409 `has_dependents` when the subject is in use; deactivate it instead."""
    service.delete_subject(db, actor=actor, subject=service.get_subject(db, subject_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- curriculum -------------------------------------------------------------------------------


@router.get(
    "/grade-levels/{grade_id}/subjects",
    response_model=Page[CurriculumItemRead],
    tags=["grade levels"],
)
def list_curriculum(
    grade_id: Id, _: Reader, db: DbSession, params: Pagination
) -> Page[CurriculumItemRead]:
    """The grade's subjects in `sort_order`."""
    return service.list_curriculum(db, get_grade(db, grade_id), params)


@router.put(
    "/grade-levels/{grade_id}/subjects",
    response_model=list[CurriculumItemRead],
    tags=["grade levels"],
)
def replace_curriculum(
    grade_id: Id,
    items: Annotated[list[CurriculumItem], Body(max_length=100)],
    actor: Manager,
    db: DbSession,
) -> list[CurriculumItemRead]:
    """Replace the grade's whole subject list; returns it in `sort_order`. Nothing changes if
    any item is invalid: a subject may appear once and must exist and be active."""
    return service.replace_curriculum(db, actor=actor, grade=get_grade(db, grade_id), items=items)
