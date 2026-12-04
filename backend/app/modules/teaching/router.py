"""Class teachers, teaching assignments and "my teaching" (FR-TCH-1, FR-TCH-2).

Reading assignments needs `academics:read`; changing them `academics:manage`. `GET
/me/teaching` is for any signed-in user (empty without a staff record).
"""

from typing import Annotated

from fastapi import APIRouter, Body, Depends, Path, Query

from app.core.db import DbSession
from app.core.pagination import Page, Pagination
from app.core.permissions import Permission, require
from app.modules.auth.dependencies import CurrentUser
from app.modules.classes.schemas import SectionRead
from app.modules.classes.service import get_section, section_read
from app.modules.teaching import service
from app.modules.teaching.schemas import AssignmentItem, AssignmentRead, ClassTeacherSet, MyTeaching
from app.modules.users.models import User

router = APIRouter(tags=["teaching"])

Reader = Annotated[User, Depends(require(Permission.ACADEMICS_READ))]
Manager = Annotated[User, Depends(require(Permission.ACADEMICS_MANAGE))]
SectionId = Annotated[int, Path(ge=1)]


@router.put("/sections/{section_id}/class-teacher", response_model=SectionRead)
def set_class_teacher(
    section_id: SectionId, body: ClassTeacherSet, actor: Manager, db: DbSession
) -> SectionRead:
    """An active teacher, or null to remove the class teacher."""
    section = service.set_class_teacher(
        db, actor=actor, section=get_section(db, section_id), staff_id=body.staff_id
    )
    return section_read(db, get_section(db, section.id))


@router.get("/sections/{section_id}/assignments", response_model=Page[AssignmentRead])
def list_assignments(
    section_id: SectionId, _: Reader, db: DbSession, params: Pagination
) -> Page[AssignmentRead]:
    """Who teaches each subject, by subject code."""
    return service.list_assignments(db, get_section(db, section_id), params)


@router.put("/sections/{section_id}/assignments", response_model=list[AssignmentRead])
def replace_assignments(
    section_id: SectionId,
    items: Annotated[list[AssignmentItem], Body(max_length=100)],
    actor: Manager,
    db: DbSession,
) -> list[AssignmentRead]:
    """Replace the whole list. Each subject must be in the grade's curriculum and each teacher
    an active teacher; nothing changes if any item is invalid."""
    return service.replace_assignments(
        db, actor=actor, section=get_section(db, section_id), items=items
    )


@router.get("/me/teaching", response_model=MyTeaching)
def my_teaching(
    user: CurrentUser,
    db: DbSession,
    academic_year_id: Annotated[
        int | None, Query(ge=1, description="Default: the current year")
    ] = None,
) -> MyTeaching:
    """The signed-in user's sections and subjects in a year."""
    return service.my_teaching(db, user, academic_year_id)
