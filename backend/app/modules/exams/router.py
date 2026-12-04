"""/exams (FR-EXM-1). Read: `academics:read`; change: `exams:manage`; reopen: admins only."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response, status

from app.core.db import DbSession
from app.core.pagination import Page, Pagination
from app.core.permissions import Permission, require
from app.modules.exams import service
from app.modules.exams.schemas import ExamCreate, ExamRead, ExamReopen, ExamUpdate
from app.modules.users.models import User

router = APIRouter(prefix="/exams", tags=["exams"])

Reader = Annotated[User, Depends(require(Permission.ACADEMICS_READ))]
Manager = Annotated[User, Depends(require(Permission.EXAMS_MANAGE))]
ExamId = Annotated[int, Path(ge=1)]


@router.get("", response_model=Page[ExamRead])
def list_exams(
    _: Reader,
    db: DbSession,
    params: Pagination,
    academic_year_id: Annotated[int | None, Query(ge=1)] = None,
) -> Page[ExamRead]:
    """By year (newest first), then midterm, final, retake."""
    return service.list_exams(db, params, year_id=academic_year_id)


@router.post("", response_model=ExamRead, status_code=status.HTTP_201_CREATED)
def create_exam(body: ExamCreate, actor: Manager, db: DbSession) -> ExamRead:
    """A draft exam; 409 `duplicate` when the year has one of this kind."""
    return service.exam_read(service.create_exam(db, actor=actor, data=body))


@router.get("/{exam_id}", response_model=ExamRead)
def read_exam(exam_id: ExamId, _: Reader, db: DbSession) -> ExamRead:
    return service.exam_read(service.get_exam(db, exam_id))


@router.patch("/{exam_id}", response_model=ExamRead)
def update_exam(exam_id: ExamId, body: ExamUpdate, actor: Manager, db: DbSession) -> ExamRead:
    exam = service.update_exam(db, actor=actor, exam=service.get_exam(db, exam_id), changes=body)
    return service.exam_read(exam)


@router.delete("/{exam_id}", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
def delete_exam(exam_id: ExamId, actor: Manager, db: DbSession) -> Response:
    service.delete_exam(db, actor=actor, exam=service.get_exam(db, exam_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{exam_id}/open", response_model=ExamRead)
def open_exam(exam_id: ExamId, actor: Manager, db: DbSession) -> ExamRead:
    """draft → open."""
    exam = service.open_exam(db, actor=actor, exam=service.get_exam(db, exam_id))
    return service.exam_read(exam)


@router.post("/{exam_id}/close", response_model=ExamRead)
def close_exam(exam_id: ExamId, actor: Manager, db: DbSession) -> ExamRead:
    """open → closed."""
    exam = service.close_exam(db, actor=actor, exam=service.get_exam(db, exam_id))
    return service.exam_read(exam)


@router.post("/{exam_id}/reopen", response_model=ExamRead)
def reopen_exam(exam_id: ExamId, body: ExamReopen, actor: Manager, db: DbSession) -> ExamRead:
    """closed → open; admins only, with a reason."""
    exam = service.reopen_exam(
        db, actor=actor, exam=service.get_exam(db, exam_id), reason=body.reason
    )
    return service.exam_read(exam)
