"""Enrollment (FR-ENR-1…6). Services never commit.

Rules:
- one enrollment per student per academic year (409 `already_enrolled`);
- only an active student is enrolled (409 `student_not_active`), only into an open year
  (409 `year_closed`), and a boys or girls section only takes students of that gender
  (409 `gender_mismatch`);
- a section at capacity refuses more students (409 `section_full`) unless `force` is set;
  forcing is recorded in the audit log;
- the enrolled date lies inside the year; roll numbers are unique among a section's active
  enrollments and new ones go after the last;
- a transfer keeps the enrollment (and so its attendance, marks and fees) and changes the
  section; a withdrawal sets the enrollment and the student to withdrawn with date and reason;
- bulk enrollment checks every student first and stores nothing if any fails.
"""

from datetime import date
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session, selectinload

from app.core import audit, clock
from app.core.audit import AuditAction
from app.core.errors import Conflict, NotFound, ValidationFailed
from app.core.pagination import Page, PageParams, paginate
from app.modules.academics.models import AcademicYear
from app.modules.academics.service import ensure_year_open
from app.modules.classes.models import Section, SectionGender
from app.modules.enrollments.models import Enrollment, EnrollmentStatus
from app.modules.enrollments.schemas import (
    BulkEnroll,
    EnrollmentCreate,
    EnrollmentRead,
    EnrollmentUpdate,
    RenumberOrder,
    RosterEntry,
    Transfer,
    Withdraw,
)
from app.modules.students.models import Student, StudentGender, StudentStatus
from app.modules.students.schemas import StatusChange
from app.modules.students.service import change_status, student_name
from app.modules.users.models import User

ENROLLMENT_FIELDS = (
    "student_id",
    "academic_year_id",
    "section_id",
    "roll_no",
    "enrolled_on",
    "status",
    "left_on",
    "leave_reason",
)
SECTION_GENDER = {SectionGender.BOYS: StudentGender.MALE, SectionGender.GIRLS: StudentGender.FEMALE}


# --- reading ----------------------------------------------------------------------------------


def _with_names(stmt: Select[Enrollment]) -> Select[Enrollment]:
    return stmt.options(
        selectinload(Enrollment.academic_year),
        selectinload(Enrollment.section).selectinload(Section.grade_level),
    )


def get_enrollment(db: Session, enrollment_id: int) -> Enrollment:
    enrollment = db.scalars(
        _with_names(select(Enrollment).where(Enrollment.id == enrollment_id)).options(
            selectinload(Enrollment.student)
        )
    ).one_or_none()
    if enrollment is None:
        raise NotFound("Enrollment not found.")
    return enrollment


def enrollment_read(e: Enrollment) -> EnrollmentRead:
    return EnrollmentRead(
        id=e.id,
        student_id=e.student_id,
        academic_year_id=e.academic_year_id,
        academic_year_name=e.academic_year.name,
        section_id=e.section_id,
        section_name=e.section.name,
        grade_level_id=e.section.grade_level_id,
        grade_level_name=e.section.grade_level.name,
        roll_no=e.roll_no,
        enrolled_on=e.enrolled_on,
        status=e.status,
        left_on=e.left_on,
        leave_reason=e.leave_reason,
        created_at=e.created_at,
        updated_at=e.updated_at,
    )


def student_history(db: Session, student: Student, params: PageParams) -> Page[EnrollmentRead]:
    """Every enrollment of the student, newest year first (FR-ENR-6)."""
    stmt = _with_names(
        select(Enrollment)
        .join(Enrollment.academic_year)
        .where(Enrollment.student_id == student.id)
        .order_by(AcademicYear.start_date.desc(), Enrollment.id)
    )
    return paginate(db, stmt, params).map(enrollment_read)


def roster(db: Session, section: Section, params: PageParams) -> Page[RosterEntry]:
    """The section's active enrollments by roll number (unnumbered last), then name."""
    stmt = (
        select(Enrollment)
        .join(Enrollment.student)
        .where(
            Enrollment.section_id == section.id,
            Enrollment.status == EnrollmentStatus.ACTIVE,
        )
        .options(selectinload(Enrollment.student))
        .order_by(
            Enrollment.roll_no.asc().nulls_last(),
            Student.first_name,
            Student.father_name,
            Enrollment.id,
        )
    )
    return paginate(db, stmt, params).map(
        lambda e: RosterEntry(
            enrollment_id=e.id,
            roll_no=e.roll_no,
            enrolled_on=e.enrolled_on,
            student_id=e.student_id,
            admission_no=e.student.admission_no,
            first_name=e.student.first_name,
            last_name=e.student.last_name,
            father_name=e.student.father_name,
            gender=e.student.gender,
            student_status=e.student.status,
        )
    )


# --- checks -----------------------------------------------------------------------------------


def _referenced_section(db: Session, section_id: int) -> Section:
    section = db.scalars(
        select(Section)
        .where(Section.id == section_id)
        .options(selectinload(Section.academic_year), selectinload(Section.grade_level))
    ).one_or_none()
    if section is None:
        raise ValidationFailed([{"field": "section_id", "code": "not_found"}])
    return section


def _active_count(db: Session, section_id: int) -> int:
    return (
        db.scalar(
            select(func.count())
            .select_from(Enrollment)
            .where(
                Enrollment.section_id == section_id,
                Enrollment.status == EnrollmentStatus.ACTIVE,
            )
        )
        or 0
    )


def _check_capacity(db: Session, section: Section, adding: int, *, force: bool) -> bool:
    """True when the section is over capacity and `force` lets it through."""
    if section.capacity is None:
        return False
    enrolled = _active_count(db, section.id)
    if enrolled + adding <= section.capacity:
        return False
    if not force:
        raise Conflict(
            f"Section {section.name} is full.",
            code="section_full",
            details={"capacity": section.capacity, "enrolled": enrolled, "adding": adding},
        )
    return True


def _gender_fits(student: Student, section: Section) -> bool:
    required = SECTION_GENDER.get(section.gender)
    return required is None or student.gender == required


def _problem(db: Session, student: Student, section: Section) -> str | None:
    """Why `student` cannot be enrolled into `section`, as an error code, or None."""
    if student.status != StudentStatus.ACTIVE:
        return "student_not_active"
    already = db.scalars(
        select(Enrollment.id).where(
            Enrollment.student_id == student.id,
            Enrollment.academic_year_id == section.academic_year_id,
        )
    ).first()
    if already is not None:
        return "already_enrolled"
    if not _gender_fits(student, section):
        return "gender_mismatch"
    return None


_PROBLEM_TEXT = {
    "student_not_active": "Only an active student can be enrolled.",
    "already_enrolled": "The student is already enrolled in this academic year.",
    "gender_mismatch": "This section is for students of the other gender.",
}


def _check_date(year: AcademicYear, day: date, field: str) -> None:
    if not year.start_date <= day <= year.end_date:
        raise ValidationFailed([{"field": field, "code": "outside_year"}])


def _next_roll(db: Session, section_id: int) -> int:
    last = db.scalar(
        select(func.max(Enrollment.roll_no)).where(
            Enrollment.section_id == section_id,
            Enrollment.status == EnrollmentStatus.ACTIVE,
        )
    )
    return (last or 0) + 1


def _roll_taken(db: Session, section_id: int, roll_no: int, exclude_id: int | None) -> bool:
    stmt = select(Enrollment.id).where(
        Enrollment.section_id == section_id,
        Enrollment.roll_no == roll_no,
        Enrollment.status == EnrollmentStatus.ACTIVE,
    )
    if exclude_id is not None:
        stmt = stmt.where(Enrollment.id != exclude_id)
    return db.scalars(stmt).first() is not None


def _roll_conflict() -> Conflict:
    return Conflict(
        "Another student in this section has this roll number.",
        code="duplicate",
        details={"field": "roll_no"},
    )


# --- writing ----------------------------------------------------------------------------------


def _create(
    db: Session,
    actor: User,
    student: Student,
    section: Section,
    *,
    enrolled_on: date,
    roll_no: int,
    forced: bool,
) -> Enrollment:
    enrollment = Enrollment(
        student_id=student.id,
        academic_year_id=section.academic_year_id,
        section_id=section.id,
        roll_no=roll_no,
        enrolled_on=enrolled_on,
        status=EnrollmentStatus.ACTIVE,
    )
    db.add(enrollment)
    db.flush()
    changes: dict[str, Any] = audit.diff({}, audit.snapshot(enrollment, ENROLLMENT_FIELDS))
    if forced:
        changes["over_capacity"] = [None, True]
    audit.record(
        db,
        actor,
        AuditAction.CREATE,
        "enrollment",
        enrollment.id,
        f"Enrolled {student_name(student)} ({student.admission_no}) in "
        f"{section.grade_level.name} {section.name}, {section.academic_year.name}"
        + (" over capacity" if forced else ""),
        changes,
    )
    return enrollment


def enroll(db: Session, *, actor: User, data: EnrollmentCreate) -> Enrollment:
    section = _referenced_section(db, data.section_id)
    ensure_year_open(section.academic_year)
    student = db.get(Student, data.student_id)
    if student is None:
        raise ValidationFailed([{"field": "student_id", "code": "not_found"}])
    problem = _problem(db, student, section)
    if problem is not None:
        raise Conflict(_PROBLEM_TEXT[problem], code=problem)
    enrolled_on = data.enrolled_on or clock.today()
    _check_date(section.academic_year, enrolled_on, "enrolled_on")
    if data.roll_no is not None and _roll_taken(db, section.id, data.roll_no, None):
        raise _roll_conflict()
    forced = _check_capacity(db, section, 1, force=data.force)
    enrollment = _create(
        db,
        actor,
        student,
        section,
        enrolled_on=enrolled_on,
        roll_no=data.roll_no or _next_roll(db, section.id),
        forced=forced,
    )
    return get_enrollment(db, enrollment.id)


def bulk_enroll(db: Session, *, actor: User, data: BulkEnroll) -> list[Enrollment]:
    """Enroll every listed student, in order, or none: problems are reported per student
    (409 `enrollment_rejected`, `details.errors`)."""
    section = _referenced_section(db, data.section_id)
    ensure_year_open(section.academic_year)
    enrolled_on = data.enrolled_on or clock.today()
    _check_date(section.academic_year, enrolled_on, "enrolled_on")
    students = {
        s.id: s for s in db.scalars(select(Student).where(Student.id.in_(data.student_ids)))
    }
    errors: list[dict[str, Any]] = []
    seen: set[int] = set()
    for student_id in data.student_ids:
        student = students.get(student_id)
        if student_id in seen:
            code: str | None = "duplicate"
        elif student is None:
            code = "not_found"
        else:
            code = _problem(db, student, section)
        seen.add(student_id)
        if code is not None:
            errors.append({"student_id": student_id, "code": code})
    if errors:
        raise Conflict(
            "Some students cannot be enrolled; nobody was enrolled.",
            code="enrollment_rejected",
            details={"errors": errors},
        )
    forced = _check_capacity(db, section, len(data.student_ids), force=data.force)
    roll = _next_roll(db, section.id)
    created = [
        _create(
            db,
            actor,
            students[student_id],
            section,
            enrolled_on=enrolled_on,
            roll_no=roll + index,
            forced=forced,
        )
        for index, student_id in enumerate(data.student_ids)
    ]
    return [get_enrollment(db, e.id) for e in created]


def update_enrollment(
    db: Session, *, actor: User, enrollment: Enrollment, changes: EnrollmentUpdate
) -> Enrollment:
    ensure_year_open(enrollment.academic_year)
    data = changes.model_dump(exclude_unset=True)
    if "enrolled_on" in data:
        if data["enrolled_on"] is None:
            raise ValidationFailed([{"field": "enrolled_on", "code": "required"}])
        _check_date(enrollment.academic_year, data["enrolled_on"], "enrolled_on")
    roll_no = data.get("roll_no")
    if roll_no is not None and _roll_taken(db, enrollment.section_id, roll_no, enrollment.id):
        raise _roll_conflict()
    before = audit.snapshot(enrollment, ENROLLMENT_FIELDS)
    for field, value in data.items():
        setattr(enrollment, field, value)
    db.flush()
    changed = audit.diff(before, audit.snapshot(enrollment, ENROLLMENT_FIELDS))
    if changed:
        audit.record(
            db,
            actor,
            AuditAction.UPDATE,
            "enrollment",
            enrollment.id,
            f"Updated the enrollment of {student_name(enrollment.student)}",
            changed,
        )
    return get_enrollment(db, enrollment.id)


def _require_active(enrollment: Enrollment) -> None:
    if enrollment.status != EnrollmentStatus.ACTIVE:
        raise Conflict("This enrollment is no longer active.", code="enrollment_not_active")


def transfer(db: Session, *, actor: User, enrollment: Enrollment, data: Transfer) -> Enrollment:
    """Move the student to another section of the same year, keeping the enrollment."""
    _require_active(enrollment)
    ensure_year_open(enrollment.academic_year)
    target = _referenced_section(db, data.section_id)
    if target.academic_year_id != enrollment.academic_year_id:
        raise ValidationFailed([{"field": "section_id", "code": "other_year"}])
    if target.id == enrollment.section_id:
        raise ValidationFailed([{"field": "section_id", "code": "same_section"}])
    if not _gender_fits(enrollment.student, target):
        raise Conflict(_PROBLEM_TEXT["gender_mismatch"], code="gender_mismatch")
    forced = _check_capacity(db, target, 1, force=data.force)
    source = enrollment.section
    before = audit.snapshot(enrollment, ENROLLMENT_FIELDS)
    enrollment.section_id = target.id
    enrollment.roll_no = _next_roll(db, target.id)
    db.flush()
    changes: dict[str, Any] = audit.diff(before, audit.snapshot(enrollment, ENROLLMENT_FIELDS))
    changes["section"] = [
        f"{source.grade_level.name} {source.name}",
        f"{target.grade_level.name} {target.name}",
    ]
    if forced:
        changes["over_capacity"] = [None, True]
    audit.record(
        db,
        actor,
        AuditAction.UPDATE,
        "enrollment",
        enrollment.id,
        f"Moved {student_name(enrollment.student)} to {target.grade_level.name} {target.name}"
        + (" over capacity" if forced else ""),
        changes,
    )
    db.expire(enrollment)
    return get_enrollment(db, enrollment.id)


def withdraw(db: Session, *, actor: User, enrollment: Enrollment, data: Withdraw) -> Enrollment:
    """End the enrollment and mark the student withdrawn, with date and reason (FR-ENR-4)."""
    _require_active(enrollment)
    ensure_year_open(enrollment.academic_year)
    if data.date < enrollment.enrolled_on:
        raise ValidationFailed([{"field": "date", "code": "before_enrolled"}])
    before = audit.snapshot(enrollment, ENROLLMENT_FIELDS)
    enrollment.status = EnrollmentStatus.WITHDRAWN
    enrollment.left_on = data.date
    enrollment.leave_reason = data.reason
    db.flush()
    audit.record(
        db,
        actor,
        AuditAction.UPDATE,
        "enrollment",
        enrollment.id,
        f"Withdrew {student_name(enrollment.student)} from {enrollment.section.name}",
        audit.diff(before, audit.snapshot(enrollment, ENROLLMENT_FIELDS)),
    )
    if enrollment.student.status != StudentStatus.WITHDRAWN:
        change_status(
            db,
            actor=actor,
            student=enrollment.student,
            change=StatusChange(status=StudentStatus.WITHDRAWN, date=data.date, reason=data.reason),
        )
    return get_enrollment(db, enrollment.id)


def renumber(db: Session, *, actor: User, section: Section, order_by: RenumberOrder) -> int:
    """Give the section's active enrollments roll numbers 1, 2, 3… by name or admission
    number (FR-ENR-5). Returns how many were numbered."""
    ensure_year_open(section.academic_year)
    order = (
        (Student.first_name, Student.father_name, Student.id)
        if order_by == RenumberOrder.NAME
        else (Student.admission_no, Student.id)
    )
    enrollments = db.scalars(
        select(Enrollment)
        .join(Enrollment.student)
        .where(Enrollment.section_id == section.id, Enrollment.status == EnrollmentStatus.ACTIVE)
        .order_by(*order)
    ).all()
    for number, enrollment in enumerate(enrollments, start=1):
        enrollment.roll_no = number
    db.flush()
    audit.record(
        db,
        actor,
        AuditAction.UPDATE,
        "section",
        section.id,
        f"Renumbered the roll of {section.grade_level.name} {section.name} by {order_by.value}",
        {"roll_numbers": [None, len(enrollments)]},
    )
    return len(enrollments)


def gender_fits(student: Student, section: Section) -> bool:
    """A boys' or girls' section takes only students of that gender."""
    return _gender_fits(student, section)


def enroll_promoted(
    db: Session, *, actor: User, student: Student, section: Section, enrolled_on: date
) -> Enrollment:
    """Year rollover (P6-07): enroll in a section of the next year at the next roll number. The
    caller has checked the student and section; a section over capacity is allowed and the
    audit record says so."""
    forced = section.capacity is not None and _active_count(db, section.id) >= section.capacity
    return _create(
        db,
        actor,
        student,
        section,
        enrolled_on=enrolled_on,
        roll_no=_next_roll(db, section.id),
        forced=forced,
    )
