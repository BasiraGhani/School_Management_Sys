"""/students, their guardians and siblings, and /guardians (FR-STU-1…4).

Read: `students:read`. Write: `students:write`. Deleting a student is admin only: it needs
`students:write` and `settings:manage`, which only the admin role has (D-039).
Teachers' own-section access arrives with P4-02.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response, status

from app.core.db import DbSession
from app.core.deps import get_storage
from app.core.pagination import Page, Pagination, SortParam
from app.core.permissions import Permission, require, require_any
from app.core.scope import ensure_student_in_scope, is_scoped, teacher_section_ids
from app.core.storage import Storage
from app.modules.documents.service import delete_student_with_files
from app.modules.students import service
from app.modules.students.models import StudentGender, StudentStatus
from app.modules.students.schemas import (
    GuardianLinkCreate,
    GuardianLinkUpdate,
    GuardianRead,
    StatusChange,
    StudentBrief,
    StudentCreate,
    StudentGuardianRead,
    StudentListItem,
    StudentRead,
    StudentTeacherRead,
    StudentUpdate,
)
from app.modules.users.models import User

router = APIRouter()

Reader = Annotated[User, Depends(require(Permission.STUDENTS_READ))]
# Everyone with students:read, and teachers for their own sections (ARCHITECTURE.md §4.3).
OwnReader = Annotated[
    User, Depends(require_any(Permission.STUDENTS_READ, Permission.STUDENTS_READ_OWN))
]
Writer = Annotated[User, Depends(require(Permission.STUDENTS_WRITE))]
Deleter = Annotated[User, Depends(require(Permission.STUDENTS_WRITE, Permission.SETTINGS_MANAGE))]
StudentId = Annotated[int, Path(ge=1)]
FileStorage = Annotated[Storage, Depends(get_storage)]
GuardianId = Annotated[int, Path(ge=1)]


@router.get("/students", response_model=Page[StudentListItem], tags=["students"])
def list_students(
    user: OwnReader,
    db: DbSession,
    params: Pagination,
    q: Annotated[
        str | None,
        Query(
            max_length=100, description="Names, admission number or phone; every word must match"
        ),
    ] = None,
    status: StudentStatus | None = None,
    gender: StudentGender | None = None,
    academic_year_id: Annotated[int | None, Query(ge=1)] = None,
    grade_level_id: Annotated[int | None, Query(ge=1)] = None,
    section_id: Annotated[int | None, Query(ge=1)] = None,
    sort: SortParam = None,
) -> Page[StudentListItem]:
    """By name by default; sortable by `name` or `admission_no`. Each student comes with
    their enrollment in the current year. A teacher sees only students actively enrolled in
    their sections of the year asked for (default: current)."""
    within = (
        teacher_section_ids(db, user, academic_year_id)
        if is_scoped(user, Permission.STUDENTS_READ)
        else None
    )
    return service.list_students(
        db,
        params,
        q=q,
        status=status,
        gender=gender,
        academic_year_id=academic_year_id,
        grade_level_id=grade_level_id,
        section_id=section_id,
        sort=sort,
        within_sections=within,
    )


@router.post(
    "/students", response_model=StudentRead, status_code=status.HTTP_201_CREATED, tags=["students"]
)
def create_student(body: StudentCreate, actor: Writer, db: DbSession) -> StudentRead:
    """Admit a student, optionally with guardians (new or existing)."""
    return service.student_read(db, service.create_student(db, actor=actor, data=body))


@router.get(
    "/students/{student_id}",
    response_model=StudentRead | StudentTeacherRead,
    tags=["students"],
)
def read_student(student_id: StudentId, user: OwnReader, db: DbSession) -> StudentTeacherRead:
    """A teacher may read only students of their sections (403 `out_of_scope`), and gets
    the record without tazkira numbers."""
    student = service.get_student(db, student_id)
    if is_scoped(user, Permission.STUDENTS_READ):
        ensure_student_in_scope(db, user, student.id)
        return service.student_teacher_read(db, student)
    return service.student_read(db, student)


@router.patch("/students/{student_id}", response_model=StudentRead, tags=["students"])
def update_student(
    student_id: StudentId, body: StudentUpdate, actor: Writer, db: DbSession
) -> StudentRead:
    student = service.update_student(
        db, actor=actor, student=service.get_student(db, student_id), changes=body
    )
    return service.student_read(db, student)


@router.post("/students/{student_id}/status", response_model=StudentRead, tags=["students"])
def change_status(
    student_id: StudentId, body: StatusChange, actor: Writer, db: DbSession
) -> StudentRead:
    """Suspend, withdraw, transfer out, graduate or reactivate, with a date and reason."""
    student = service.change_status(
        db, actor=actor, student=service.get_student(db, student_id), change=body
    )
    return service.student_read(db, student)


@router.delete(
    "/students/{student_id}",
    tags=["students"],
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def delete_student(
    student_id: StudentId, actor: Deleter, db: DbSession, storage: FileStorage
) -> Response:
    """Admin only, and only for a student nothing else refers to (409 `has_dependents`).
    Their photo and documents are removed too."""
    delete_student_with_files(db, storage, actor=actor, student=service.get_student(db, student_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- guardians --------------------------------------------------------------------------------


@router.get(
    "/students/{student_id}/guardians",
    response_model=Page[StudentGuardianRead],
    tags=["students"],
)
def list_guardians(
    student_id: StudentId, _: Reader, db: DbSession, params: Pagination
) -> Page[StudentGuardianRead]:
    """In the order they were linked."""
    return service.list_guardians_of(service.get_student(db, student_id), params)


@router.post(
    "/students/{student_id}/guardians",
    response_model=StudentRead,
    status_code=status.HTTP_201_CREATED,
    tags=["students"],
)
def add_guardian(
    student_id: StudentId, body: GuardianLinkCreate, actor: Writer, db: DbSession
) -> StudentRead:
    """Link a new or existing guardian. The first guardian becomes primary."""
    student = service.add_guardian(
        db, actor=actor, student=service.get_student(db, student_id), data=body
    )
    return service.student_read(db, student)


@router.patch(
    "/students/{student_id}/guardians/{guardian_id}",
    response_model=StudentRead,
    tags=["students"],
)
def update_guardian(
    student_id: StudentId,
    guardian_id: GuardianId,
    body: GuardianLinkUpdate,
    actor: Writer,
    db: DbSession,
) -> StudentRead:
    """Change the relation, make this guardian primary, or edit the guardian's details."""
    student = service.update_guardian(
        db,
        actor=actor,
        student=service.get_student(db, student_id),
        guardian_id=guardian_id,
        changes=body,
    )
    return service.student_read(db, student)


@router.delete(
    "/students/{student_id}/guardians/{guardian_id}",
    response_model=StudentRead,
    tags=["students"],
)
def remove_guardian(
    student_id: StudentId, guardian_id: GuardianId, actor: Writer, db: DbSession
) -> StudentRead:
    """Unlink a guardian; the next one becomes primary if this was the primary."""
    student = service.remove_guardian(
        db, actor=actor, student=service.get_student(db, student_id), guardian_id=guardian_id
    )
    return service.student_read(db, student)


@router.get("/students/{student_id}/siblings", response_model=Page[StudentBrief], tags=["students"])
def list_siblings(
    student_id: StudentId, _: Reader, db: DbSession, params: Pagination
) -> Page[StudentBrief]:
    """Students who share a guardian with this one."""
    return service.list_siblings(db, service.get_student(db, student_id), params)


@router.get("/guardians", response_model=Page[GuardianRead], tags=["students"])
def find_guardians(
    _: Reader,
    db: DbSession,
    params: Pagination,
    phone: Annotated[str, Query(min_length=3, max_length=30, description="Part of a phone")],
) -> Page[GuardianRead]:
    """Find an existing guardian to link, by phone."""
    return service.find_guardians(db, params, phone=phone)
