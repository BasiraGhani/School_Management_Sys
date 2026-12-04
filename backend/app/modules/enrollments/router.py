"""/enrollments, a student's enrollment history and a section's roster (FR-ENR-1…6).

Writes need `enrollment:manage`. Reading a history or roster needs `students:read`
(teachers' own-section rosters arrive with P4-02).
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, status

from app.core.db import DbSession
from app.core.pagination import Page, Pagination
from app.core.permissions import Permission, require, require_any
from app.core.scope import ensure_section_in_scope, is_scoped
from app.modules.classes.service import get_section
from app.modules.enrollments import service
from app.modules.enrollments.schemas import (
    BulkEnroll,
    EnrollmentCreate,
    EnrollmentRead,
    EnrollmentUpdate,
    Renumber,
    RenumberResult,
    RosterEntry,
    Transfer,
    Withdraw,
)
from app.modules.students.service import get_student
from app.modules.users.models import User

router = APIRouter()

Reader = Annotated[User, Depends(require(Permission.STUDENTS_READ))]
OwnReader = Annotated[
    User, Depends(require_any(Permission.STUDENTS_READ, Permission.STUDENTS_READ_OWN))
]
Manager = Annotated[User, Depends(require(Permission.ENROLLMENT_MANAGE))]
Id = Annotated[int, Path(ge=1)]


@router.post(
    "/enrollments",
    response_model=EnrollmentRead,
    status_code=status.HTTP_201_CREATED,
    tags=["enrollment"],
)
def enroll(body: EnrollmentCreate, actor: Manager, db: DbSession) -> EnrollmentRead:
    """409 `already_enrolled`, `student_not_active`, `year_closed`, `gender_mismatch`, or
    `section_full` (unless `force`)."""
    return service.enrollment_read(service.enroll(db, actor=actor, data=body))


@router.post(
    "/enrollments/bulk",
    response_model=list[EnrollmentRead],
    status_code=status.HTTP_201_CREATED,
    tags=["enrollment"],
)
def bulk_enroll(body: BulkEnroll, actor: Manager, db: DbSession) -> list[EnrollmentRead]:
    """All or nothing: 409 `enrollment_rejected` lists each student's problem in
    `details.errors` ([{student_id, code}])."""
    return [service.enrollment_read(e) for e in service.bulk_enroll(db, actor=actor, data=body)]


@router.patch("/enrollments/{enrollment_id}", response_model=EnrollmentRead, tags=["enrollment"])
def update_enrollment(
    enrollment_id: Id, body: EnrollmentUpdate, actor: Manager, db: DbSession
) -> EnrollmentRead:
    """Roll number and enrolled date."""
    enrollment = service.update_enrollment(
        db, actor=actor, enrollment=service.get_enrollment(db, enrollment_id), changes=body
    )
    return service.enrollment_read(enrollment)


@router.post(
    "/enrollments/{enrollment_id}/transfer", response_model=EnrollmentRead, tags=["enrollment"]
)
def transfer(enrollment_id: Id, body: Transfer, actor: Manager, db: DbSession) -> EnrollmentRead:
    """Move to another section of the same year; the enrollment (and what hangs on it) stays."""
    enrollment = service.transfer(
        db, actor=actor, enrollment=service.get_enrollment(db, enrollment_id), data=body
    )
    return service.enrollment_read(enrollment)


@router.post(
    "/enrollments/{enrollment_id}/withdraw", response_model=EnrollmentRead, tags=["enrollment"]
)
def withdraw(enrollment_id: Id, body: Withdraw, actor: Manager, db: DbSession) -> EnrollmentRead:
    """Ends the enrollment and marks the student withdrawn, with the date and reason."""
    enrollment = service.withdraw(
        db, actor=actor, enrollment=service.get_enrollment(db, enrollment_id), data=body
    )
    return service.enrollment_read(enrollment)


@router.get(
    "/students/{student_id}/enrollments",
    response_model=Page[EnrollmentRead],
    tags=["enrollment"],
)
def student_history(
    student_id: Id, _: Reader, db: DbSession, params: Pagination
) -> Page[EnrollmentRead]:
    """Newest year first."""
    return service.student_history(db, get_student(db, student_id), params)


@router.get("/sections/{section_id}/roster", response_model=Page[RosterEntry], tags=["enrollment"])
def roster(section_id: Id, user: OwnReader, db: DbSession, params: Pagination) -> Page[RosterEntry]:
    """Active students by roll number. A teacher may read only their own sections' rosters
    (403 `out_of_scope`)."""
    section = get_section(db, section_id)
    if is_scoped(user, Permission.STUDENTS_READ):
        ensure_section_in_scope(db, user, section)
    return service.roster(db, section, params)


@router.post("/sections/{section_id}/renumber", response_model=RenumberResult, tags=["enrollment"])
def renumber(section_id: Id, body: Renumber, actor: Manager, db: DbSession) -> RenumberResult:
    """Roll numbers 1, 2, 3… by name or by admission number."""
    count = service.renumber(
        db, actor=actor, section=get_section(db, section_id), order_by=body.order_by
    )
    return RenumberResult(renumbered=count)
