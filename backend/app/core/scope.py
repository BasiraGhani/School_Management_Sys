"""Teacher row scope (ARCHITECTURE.md §4.3, FR-AUTH-5).

A teacher's **sections** in a year are those where they are class teacher or teach a subject;
their **mark sheets** are the (section, subject) pairs they teach. A user is linked to a
teacher through `staff.user_id`; a user with no staff record has an empty scope, not an
error. Users who also hold the unscoped permission (e.g. `students:read`) are not restricted:
callers ask `is_scoped()` first.
"""

from sqlalchemy import select, union
from sqlalchemy.orm import Session

from app.core.errors import Forbidden
from app.core.permissions import Permission, permissions_for
from app.modules.academics.models import AcademicYear
from app.modules.academics.service import get_current_year
from app.modules.classes.models import Section
from app.modules.enrollments.models import Enrollment, EnrollmentStatus
from app.modules.staff.models import Staff
from app.modules.teaching.models import TeachingAssignment
from app.modules.users.models import User


def is_scoped(user: User, unscoped: Permission) -> bool:
    """True when the user may only see their own sections for this kind of data: they do not
    hold `unscoped` (e.g. `students:read`)."""
    return unscoped not in permissions_for(user)


def staff_id_of(db: Session, user: User) -> int | None:
    return db.scalars(select(Staff.id).where(Staff.user_id == user.id)).one_or_none()


def scope_year(db: Session, year_id: int | None) -> int | None:
    """The year a scope is taken in: the one asked for, else the current year."""
    if year_id is not None:
        return year_id
    current: AcademicYear | None = get_current_year(db)
    return current.id if current else None


def teacher_section_ids(db: Session, user: User, year_id: int | None) -> set[int]:
    """Sections of `year_id` (default: current) where the user is class teacher or teaches."""
    staff_id = staff_id_of(db, user)
    year = scope_year(db, year_id)
    if staff_id is None or year is None:
        return set()
    class_teacher = select(Section.id).where(
        Section.academic_year_id == year, Section.class_teacher_id == staff_id
    )
    teaches = (
        select(TeachingAssignment.section_id)
        .join(TeachingAssignment.section)
        .where(Section.academic_year_id == year, TeachingAssignment.staff_id == staff_id)
    )
    return set(db.scalars(select(union(class_teacher, teaches).subquery().c[0])))


def teacher_sheet_pairs(db: Session, user: User, year_id: int | None) -> set[tuple[int, int]]:
    """(section_id, subject_id) pairs the user teaches in `year_id` (default: current)."""
    staff_id = staff_id_of(db, user)
    year = scope_year(db, year_id)
    if staff_id is None or year is None:
        return set()
    rows = db.execute(
        select(TeachingAssignment.section_id, TeachingAssignment.subject_id)
        .join(TeachingAssignment.section)
        .where(Section.academic_year_id == year, TeachingAssignment.staff_id == staff_id)
    )
    return {(section_id, subject_id) for section_id, subject_id in rows}


def out_of_scope() -> Forbidden:
    return Forbidden("This is outside your classes.", code="out_of_scope")


def ensure_section_in_scope(db: Session, user: User, section: Section) -> None:
    """403 `out_of_scope` unless the user teaches in or is class teacher of `section`."""
    if section.id not in teacher_section_ids(db, user, section.academic_year_id):
        raise out_of_scope()


def ensure_student_in_scope(db: Session, user: User, student_id: int) -> None:
    """403 `out_of_scope` unless the student is actively enrolled in one of the user's
    sections of the current year."""
    sections = teacher_section_ids(db, user, None)
    enrolled = db.scalars(
        select(Enrollment.id).where(
            Enrollment.student_id == student_id,
            Enrollment.section_id.in_(sections),
            Enrollment.status == EnrollmentStatus.ACTIVE,
        )
    ).first()
    if enrolled is None:
        raise out_of_scope()
