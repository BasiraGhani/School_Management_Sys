"""Students and guardians (FR-STU-1…4). Services never commit.

Rules:
- `search_text` (names, admission number, phone; normalised) is rebuilt on every write;
- the admission number comes from the school's format (`next_number("admission")`) unless
  an unused one is given;
- a student with any guardian has exactly one primary guardian: the first one linked is
  primary, making another primary clears the old flag in the same transaction, and removing
  the primary promotes the next guardian;
- a guardian linked to no student any more is deleted;
- status changes carry a date and a reason and are audited.
"""

from pathlib import PurePosixPath
from typing import Any

from sqlalchemy import Select, exists, or_, select, update
from sqlalchemy.orm import QueryableAttribute, Session, selectinload

from app.core import audit
from app.core.audit import AuditAction
from app.core.config import API_PREFIX
from app.core.db import delete_or_conflict
from app.core.errors import Conflict, NotFound, ValidationFailed
from app.core.pagination import Page, PageParams, paginate, sort_order
from app.core.text import LIKE_ESCAPE, contains_pattern, normalize_digits, normalize_search_text
from app.modules.academics.models import AcademicYear
from app.modules.classes.models import Section
from app.modules.enrollments.models import Enrollment, EnrollmentStatus
from app.modules.settings.service import next_number
from app.modules.students.models import (
    Guardian,
    Student,
    StudentGender,
    StudentGuardian,
    StudentStatus,
)
from app.modules.students.schemas import (
    MAX_GUARDIANS,
    EnrollmentSummary,
    GuardianCreate,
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

STUDENT_FIELDS = (
    "admission_no",
    "first_name",
    "last_name",
    "father_name",
    "grandfather_name",
    "name_en",
    "gender",
    "date_of_birth",
    "place_of_birth",
    "tazkira_no",
    "phone",
    "province",
    "district",
    "address",
    "previous_school",
    "admission_date",
    "status",
    "status_date",
    "status_reason",
    "notes",
)
REQUIRED_FIELDS = ("admission_no", "first_name", "father_name", "gender", "admission_date")
GUARDIAN_FIELDS = ("full_name", "phone", "phone_alt", "occupation", "address", "tazkira_no")
SORTABLE: dict[str, QueryableAttribute[Any]] = {
    "name": Student.first_name,
    "admission_no": Student.admission_no,
}
SEARCH_TEXT_LENGTH = 600


def photo_url(student: Student) -> str | None:
    """Versioned URL of the photo (the random file name changes with each upload)."""
    if not student.photo_path:
        return None
    version = PurePosixPath(student.photo_path).stem[:12]
    return f"{API_PREFIX}/students/{student.id}/photo?v={version}"


def student_name(student: Student) -> str:
    return " ".join(part for part in (student.first_name, student.last_name) if part)


def _search_text(student: Student) -> str:
    parts = (
        student.first_name,
        student.last_name,
        student.father_name,
        student.grandfather_name,
        student.name_en,
        student.admission_no,
        student.phone,
    )
    return normalize_search_text(" ".join(p for p in parts if p))[:SEARCH_TEXT_LENGTH]


def _required(data: dict[str, Any], fields: tuple[str, ...]) -> None:
    """PATCH: these fields may be left out but not set to null."""
    missing = [{"field": f, "code": "required"} for f in fields if f in data and data[f] is None]
    if missing:
        raise ValidationFailed(missing)


# --- reading ----------------------------------------------------------------------------------


def get_student(db: Session, student_id: int) -> Student:
    student = db.scalars(
        select(Student)
        .where(Student.id == student_id)
        .options(selectinload(Student.guardian_links).selectinload(StudentGuardian.guardian))
    ).one_or_none()
    if student is None:
        raise NotFound("Student not found.")
    return student


def guardian_read(link: StudentGuardian) -> StudentGuardianRead:
    g = link.guardian
    return StudentGuardianRead(
        guardian_id=g.id,
        full_name=g.full_name,
        phone=g.phone,
        phone_alt=g.phone_alt,
        occupation=g.occupation,
        address=g.address,
        tazkira_no=g.tazkira_no,
        relation=link.relation,
        is_primary=link.is_primary,
    )


def current_enrollments(db: Session, student_ids: list[int]) -> dict[int, EnrollmentSummary]:
    """Each student's enrollment in the current academic year, in one query."""
    if not student_ids:
        return {}
    rows = db.scalars(
        select(Enrollment)
        .join(Enrollment.academic_year)
        .where(AcademicYear.is_current.is_(True), Enrollment.student_id.in_(student_ids))
        .options(
            selectinload(Enrollment.academic_year),
            selectinload(Enrollment.section).selectinload(Section.grade_level),
        )
    )
    return {
        e.student_id: EnrollmentSummary(
            id=e.id,
            academic_year_id=e.academic_year_id,
            academic_year_name=e.academic_year.name,
            section_id=e.section_id,
            section_name=e.section.name,
            grade_level_id=e.section.grade_level_id,
            grade_level_name=e.section.grade_level.name,
            roll_no=e.roll_no,
            status=e.status,
        )
        for e in rows
    }


def student_teacher_read(db: Session, student: Student) -> StudentTeacherRead:
    """The record without tazkira numbers, for a teacher's own student."""
    return StudentTeacherRead.model_validate(student_read(db, student).model_dump())


def student_read(db: Session, student: Student) -> StudentRead:
    return StudentRead(
        **{field: getattr(student, field) for field in STUDENT_FIELDS},
        id=student.id,
        guardians=[guardian_read(link) for link in student.guardian_links],
        current_enrollment=current_enrollments(db, [student.id]).get(student.id),
        photo_url=photo_url(student),
        created_at=student.created_at,
        updated_at=student.updated_at,
    )


def students_query(
    *,
    q: str | None = None,
    status: StudentStatus | None = None,
    gender: StudentGender | None = None,
    academic_year_id: int | None = None,
    grade_level_id: int | None = None,
    section_id: int | None = None,
    sort: str | None = None,
    within_sections: set[int] | None = None,
) -> Select[Student]:
    """The students matching a search and filters, in order (the list and the export).

    Every word of `q` must appear in the student's names, admission number or phone;
    Persian and Arabic digits and letter forms match either way (FR-I18N-4). The year, grade
    and section filters match the student's enrollments (any status)."""
    stmt = select(Student)
    for word in normalize_search_text(q or "").split():
        stmt = stmt.where(Student.search_text.ilike(contains_pattern(word), escape=LIKE_ESCAPE))
    if status is not None:
        stmt = stmt.where(Student.status == status)
    if gender is not None:
        stmt = stmt.where(Student.gender == gender)
    if academic_year_id is not None or grade_level_id is not None or section_id is not None:
        enrolled = select(Enrollment.student_id).join(Enrollment.section)
        if academic_year_id is not None:
            enrolled = enrolled.where(Enrollment.academic_year_id == academic_year_id)
        if grade_level_id is not None:
            enrolled = enrolled.where(Section.grade_level_id == grade_level_id)
        if section_id is not None:
            enrolled = enrolled.where(Enrollment.section_id == section_id)
        stmt = stmt.where(Student.id.in_(enrolled))
    if within_sections is not None:
        # A teacher's scope: students actively enrolled in one of their sections.
        stmt = stmt.where(
            Student.id.in_(
                select(Enrollment.student_id).where(
                    Enrollment.section_id.in_(within_sections),
                    Enrollment.status == EnrollmentStatus.ACTIVE,
                )
            )
        )
    extra = [Student.father_name] if (sort or "name").lstrip("-") == "name" else []
    return stmt.order_by(*sort_order(sort, SORTABLE, default="name"), *extra, Student.id)


def list_students(
    db: Session,
    params: PageParams,
    *,
    q: str | None = None,
    status: StudentStatus | None = None,
    gender: StudentGender | None = None,
    academic_year_id: int | None = None,
    grade_level_id: int | None = None,
    section_id: int | None = None,
    sort: str | None = None,
    within_sections: set[int] | None = None,
) -> Page[StudentListItem]:
    """One page of `students_query`, each with their current enrollment and photo URL."""
    stmt = students_query(
        q=q,
        status=status,
        gender=gender,
        academic_year_id=academic_year_id,
        grade_level_id=grade_level_id,
        section_id=section_id,
        sort=sort,
        within_sections=within_sections,
    )
    page = paginate(db, stmt, params)
    current = current_enrollments(db, [student.id for student in page.items])
    return page.map(
        lambda student: StudentListItem.model_validate(student).model_copy(
            update={"current_enrollment": current.get(student.id), "photo_url": photo_url(student)}
        )
    )


# --- writing ----------------------------------------------------------------------------------


def _admission_taken(db: Session, number: str, exclude_id: int | None = None) -> bool:
    stmt = select(Student.id).where(Student.admission_no == number)
    if exclude_id is not None:
        stmt = stmt.where(Student.id != exclude_id)
    return db.scalars(stmt).first() is not None


def create_student(db: Session, *, actor: User, data: StudentCreate) -> Student:
    """Create a student, with their guardians if given (the first is primary unless one is
    marked). The whole request succeeds or nothing is stored."""
    primaries = [i for i, link in enumerate(data.guardians) if link.is_primary]
    if len(primaries) > 1:
        raise ValidationFailed([{"field": "guardians", "code": "multiple_primary"}])
    if data.admission_no is not None:
        if _admission_taken(db, data.admission_no):
            raise Conflict(
                "A student with this admission number exists.",
                code="duplicate",
                details={"field": "admission_no"},
            )
        admission_no = data.admission_no
    else:
        admission_no = next_number(db, "admission", taken=lambda n: _admission_taken(db, n))

    student = Student(
        **data.model_dump(exclude={"admission_no", "guardians"}),
        admission_no=admission_no,
        status=StudentStatus.ACTIVE,
        search_text="",
    )
    student.search_text = _search_text(student)
    db.add(student)
    db.flush()
    audit.record(
        db,
        actor,
        AuditAction.CREATE,
        "student",
        student.id,
        f"Admitted {student_name(student)} ({student.admission_no})",
        audit.diff({}, audit.snapshot(student, STUDENT_FIELDS)),
    )
    primary = primaries[0] if primaries else 0
    for index, link in enumerate(data.guardians):
        _link_guardian(
            db,
            actor,
            student,
            link,
            primary=index == primary,
            field=f"guardians.{index}.guardian_id",
        )
    return get_student(db, student.id)


def update_student(
    db: Session, *, actor: User, student: Student, changes: StudentUpdate
) -> Student:
    data = changes.model_dump(exclude_unset=True)
    _required(data, REQUIRED_FIELDS)
    if "admission_no" in data and _admission_taken(db, data["admission_no"], student.id):
        raise Conflict(
            "A student with this admission number exists.",
            code="duplicate",
            details={"field": "admission_no"},
        )
    before = audit.snapshot(student, STUDENT_FIELDS)
    for field, value in data.items():
        setattr(student, field, value)
    student.search_text = _search_text(student)
    db.flush()
    changed = audit.diff(before, audit.snapshot(student, STUDENT_FIELDS))
    if changed:
        audit.record(
            db,
            actor,
            AuditAction.UPDATE,
            "student",
            student.id,
            f"Updated {student_name(student)} ({student.admission_no})",
            changed,
        )
    return student


def change_status(db: Session, *, actor: User, student: Student, change: StatusChange) -> Student:
    """Move a student to another status, with the date and reason (FR-STU-4)."""
    if change.status == student.status:
        raise ValidationFailed([{"field": "status", "code": "unchanged"}])
    before = audit.snapshot(student, ("status", "status_date", "status_reason"))
    student.status = change.status
    student.status_date = change.date
    student.status_reason = change.reason
    db.flush()
    audit.record(
        db,
        actor,
        AuditAction.UPDATE,
        "student",
        student.id,
        f"Changed the status of {student_name(student)} ({student.admission_no}) "
        f"to {change.status.value}",
        audit.diff(before, audit.snapshot(student, ("status", "status_date", "status_reason"))),
    )
    return student


def delete_student(db: Session, *, actor: User, student: Student) -> None:
    """Only a student nothing else refers to (409 `has_dependents` otherwise). Guardians left
    without any student are deleted too."""
    guardian_ids = [link.guardian_id for link in student.guardian_links]
    student_id, label = student.id, f"{student_name(student)} ({student.admission_no})"
    delete_or_conflict(db, student, "student")
    _delete_orphans(db, guardian_ids)
    audit.record(db, actor, AuditAction.DELETE, "student", student_id, f"Deleted {label}")


# --- guardians --------------------------------------------------------------------------------


def _delete_orphans(db: Session, guardian_ids: list[int]) -> None:
    for guardian in db.scalars(select(Guardian).where(Guardian.id.in_(guardian_ids))):
        linked = db.scalar(select(exists().where(StudentGuardian.guardian_id == guardian.id)))
        if not linked:
            db.delete(guardian)
    db.flush()


def _set_primary(db: Session, student: Student, link: StudentGuardian) -> None:
    """Make `link` the student's only primary guardian. The old flag is cleared in its own
    statement first, so the one-primary index never sees two."""
    db.execute(
        update(StudentGuardian)
        .where(
            StudentGuardian.student_id == student.id,
            StudentGuardian.id != link.id,
            StudentGuardian.is_primary.is_(True),
        )
        .values(is_primary=False)
        .execution_options(synchronize_session="fetch")
    )
    link.is_primary = True
    db.flush()


def _new_guardian(db: Session, actor: User, data: GuardianCreate) -> Guardian:
    guardian = Guardian(**data.model_dump())
    db.add(guardian)
    db.flush()
    audit.record(
        db,
        actor,
        AuditAction.CREATE,
        "guardian",
        guardian.id,
        f"Added guardian {guardian.full_name}",
        audit.diff({}, audit.snapshot(guardian, GUARDIAN_FIELDS)),
    )
    return guardian


def _link_guardian(
    db: Session,
    actor: User,
    student: Student,
    data: GuardianLinkCreate,
    *,
    primary: bool,
    field: str,
) -> StudentGuardian:
    if data.guardian_id is not None:
        guardian = db.get(Guardian, data.guardian_id)
        if guardian is None:
            raise ValidationFailed([{"field": field, "code": "not_found"}])
        already = db.scalar(
            select(
                exists().where(
                    StudentGuardian.student_id == student.id,
                    StudentGuardian.guardian_id == guardian.id,
                )
            )
        )
        if already:
            raise Conflict(
                "This guardian is already linked to the student.",
                code="duplicate",
                details={"field": field},
            )
    else:
        assert data.guardian is not None  # the schema requires one of the two
        guardian = _new_guardian(db, actor, data.guardian)
    link = StudentGuardian(
        student_id=student.id, guardian_id=guardian.id, relation=data.relation, is_primary=False
    )
    db.add(link)
    db.flush()
    if primary:
        _set_primary(db, student, link)
    audit.record(
        db,
        actor,
        AuditAction.UPDATE,
        "student",
        student.id,
        f"Linked guardian {guardian.full_name} to {student_name(student)}",
        {"guardian": [None, guardian.full_name], "relation": [None, data.relation.value]},
    )
    return link


def _link_of(student: Student, guardian_id: int) -> StudentGuardian:
    for link in student.guardian_links:
        if link.guardian_id == guardian_id:
            return link
    raise NotFound("This guardian is not linked to the student.")


def list_guardians_of(student: Student, params: PageParams) -> Page[StudentGuardianRead]:
    """The student's guardians in the order they were linked (already loaded with the
    student, so the page is cut in memory)."""
    items = [guardian_read(link) for link in student.guardian_links]
    start = (params.page - 1) * params.page_size
    return Page[StudentGuardianRead](
        items=items[start : start + params.page_size],
        total=len(items),
        page=params.page,
        page_size=params.page_size,
    )


def add_guardian(
    db: Session, *, actor: User, student: Student, data: GuardianLinkCreate
) -> Student:
    if len(student.guardian_links) >= MAX_GUARDIANS:
        raise Conflict(f"A student can have at most {MAX_GUARDIANS} guardians.", code="too_many")
    first = not student.guardian_links
    _link_guardian(db, actor, student, data, primary=first or data.is_primary, field="guardian_id")
    db.expire(student)
    return get_student(db, student.id)


def update_guardian(
    db: Session, *, actor: User, student: Student, guardian_id: int, changes: GuardianLinkUpdate
) -> Student:
    link = _link_of(student, guardian_id)
    data = changes.model_dump(exclude_unset=True)
    _required(data, ("relation", "is_primary", "full_name", "phone"))
    if data.get("is_primary") is False and link.is_primary:
        raise Conflict(
            "A student needs a primary guardian; make another guardian primary instead.",
            code="primary_required",
        )
    guardian = link.guardian
    before = audit.snapshot(guardian, GUARDIAN_FIELDS)
    for field in GUARDIAN_FIELDS:
        if field in data:
            setattr(guardian, field, data[field])
    if "relation" in data and data["relation"] != link.relation:
        audit.record(
            db,
            actor,
            AuditAction.UPDATE,
            "student",
            student.id,
            f"Changed how {guardian.full_name} is related to {student_name(student)}",
            {"relation": [link.relation.value, data["relation"].value]},
        )
        link.relation = data["relation"]
    if data.get("is_primary") and not link.is_primary:
        old = next((other for other in student.guardian_links if other.is_primary), None)
        _set_primary(db, student, link)
        audit.record(
            db,
            actor,
            AuditAction.UPDATE,
            "student",
            student.id,
            f"Made {guardian.full_name} the primary guardian of {student_name(student)}",
            {"primary_guardian": [old.guardian.full_name if old else None, guardian.full_name]},
        )
    db.flush()
    changed = audit.diff(before, audit.snapshot(guardian, GUARDIAN_FIELDS))
    if changed:
        audit.record(
            db,
            actor,
            AuditAction.UPDATE,
            "guardian",
            guardian.id,
            f"Updated guardian {guardian.full_name}",
            changed,
        )
    db.expire(student)
    return get_student(db, student.id)


def remove_guardian(db: Session, *, actor: User, student: Student, guardian_id: int) -> Student:
    """Unlink a guardian. If it was the primary, the next guardian becomes primary."""
    link = _link_of(student, guardian_id)
    name, was_primary = link.guardian.full_name, link.is_primary
    student.guardian_links.remove(link)
    db.flush()
    if was_primary and student.guardian_links:
        _set_primary(db, student, student.guardian_links[0])
    _delete_orphans(db, [guardian_id])
    audit.record(
        db,
        actor,
        AuditAction.UPDATE,
        "student",
        student.id,
        f"Removed guardian {name} from {student_name(student)}",
        {"guardian": [name, None]},
    )
    db.expire(student)
    return get_student(db, student.id)


def find_guardians(db: Session, params: PageParams, *, phone: str) -> Page[GuardianRead]:
    """Guardians whose phone contains `phone` (Persian and Arabic digits accepted), with the
    students they are linked to, so the user can tell them apart."""
    digits = normalize_digits(phone).strip()
    stmt = (
        select(Guardian)
        .where(
            or_(
                Guardian.phone.ilike(contains_pattern(digits), escape=LIKE_ESCAPE),
                Guardian.phone_alt.ilike(contains_pattern(digits), escape=LIKE_ESCAPE),
            )
        )
        .options(selectinload(Guardian.student_links).selectinload(StudentGuardian.student))
        .order_by(Guardian.full_name, Guardian.id)
    )
    return paginate(db, stmt, params).map(
        lambda g: GuardianRead(
            id=g.id,
            full_name=g.full_name,
            phone=g.phone,
            phone_alt=g.phone_alt,
            occupation=g.occupation,
            students=[StudentBrief.model_validate(link.student) for link in g.student_links],
        )
    )


def siblings_query(student: Student) -> Select[Student]:
    """Other students who share at least one guardian with `student`."""
    shared = select(StudentGuardian.guardian_id).where(StudentGuardian.student_id == student.id)
    return (
        select(Student)
        .where(
            Student.id != student.id,
            Student.guardian_links.any(StudentGuardian.guardian_id.in_(shared)),
        )
        .order_by(Student.first_name, Student.father_name, Student.id)
    )


def list_siblings(db: Session, student: Student, params: PageParams) -> Page[StudentBrief]:
    return paginate(db, siblings_query(student), params).map(StudentBrief.model_validate)
