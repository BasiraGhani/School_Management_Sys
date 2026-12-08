"""Promotion and year rollover (FR-PRO-1…4, NFR-REL-2). Services never commit: an apply runs in
the request's one transaction, so any failure rolls it all back.

The students of a source section are its enrollments that are active or completed (withdrawn
ones are ignored); completed ones are there so that a second apply can report them as skipped.
"""

from collections import defaultdict
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core import audit
from app.core.audit import AuditAction
from app.core.errors import Conflict, ValidationFailed
from app.modules.academics.models import AcademicYear
from app.modules.academics.service import ensure_year_open
from app.modules.classes.models import GradeLevel, Section
from app.modules.enrollments.models import Enrollment, EnrollmentStatus
from app.modules.enrollments.service import enroll_promoted, gender_fits
from app.modules.promotion import rules
from app.modules.promotion.rules import Action, Reason
from app.modules.promotion.schemas import (
    CopyResult,
    CopyStructure,
    PreviewSection,
    PreviewStudent,
    RolloverApply,
    RolloverPreview,
    RolloverResult,
    RolloverStudent,
    StudentOverride,
)
from app.modules.results.models import AnnualResult
from app.modules.staff.models import Staff, StaffStatus, StaffType
from app.modules.students.models import StudentStatus
from app.modules.students.schemas import StatusChange
from app.modules.students.service import change_status, student_name
from app.modules.subjects.models import GradeSubject
from app.modules.teaching.models import TeachingAssignment
from app.modules.users.models import User


def _years(db: Session, source: AcademicYear, target_year_id: int) -> AcademicYear:
    target = db.get(AcademicYear, target_year_id)
    if target is None:
        raise ValidationFailed([{"field": "target_year_id", "code": "not_found"}])
    if target.id == source.id:
        raise ValidationFailed([{"field": "target_year_id", "code": "same_year"}])
    return target


def _sections(db: Session, year_id: int) -> list[Section]:
    return list(
        db.scalars(
            select(Section)
            .join(Section.grade_level)
            .where(Section.academic_year_id == year_id)
            .options(selectinload(Section.grade_level), selectinload(Section.academic_year))
            .order_by(GradeLevel.level_number, Section.name, Section.id)
        )
    )


def _label(section: Section) -> str:
    return f"{section.grade_level.name} {section.name}"


# --- copy structure ---------------------------------------------------------------------------


def copy_structure(
    db: Session, *, actor: User, source: AcademicYear, data: CopyStructure
) -> CopyResult:
    """Create in the target year every section (by grade and name) it does not have yet, and
    with `include_assignments` their class teachers and teaching assignments, keeping only
    active teachers and subjects still in the grade's curriculum."""
    target = _years(db, source, data.target_year_id)
    ensure_year_open(target)
    existing = {(s.grade_level_id, s.name) for s in _sections(db, target.id)}
    active_teachers = set(
        db.scalars(
            select(Staff.id).where(
                Staff.status == StaffStatus.ACTIVE, Staff.staff_type == StaffType.TEACHER
            )
        )
    )
    curricula: dict[int, set[int]] = defaultdict(set)
    for grade_id, subject_id in db.execute(
        select(GradeSubject.grade_level_id, GradeSubject.subject_id)
    ):
        curricula[grade_id].add(subject_id)
    created: list[str] = []
    skipped = class_teachers = assignments = 0
    for section in _sections(db, source.id):
        if (section.grade_level_id, section.name) in existing:
            skipped += 1
            continue
        teacher = section.class_teacher_id if data.include_assignments else None
        copy = Section(
            academic_year_id=target.id,
            grade_level_id=section.grade_level_id,
            name=section.name,
            shift_id=section.shift_id,
            gender=section.gender,
            capacity=section.capacity,
            room=section.room,
            class_teacher_id=teacher if teacher in active_teachers else None,
        )
        db.add(copy)
        db.flush()
        class_teachers += copy.class_teacher_id is not None
        if data.include_assignments:
            for a in db.scalars(
                select(TeachingAssignment).where(TeachingAssignment.section_id == section.id)
            ):
                if (
                    a.staff_id in active_teachers
                    and a.subject_id in curricula[section.grade_level_id]
                ):
                    db.add(
                        TeachingAssignment(
                            section_id=copy.id, subject_id=a.subject_id, staff_id=a.staff_id
                        )
                    )
                    assignments += 1
        created.append(_label(section))
    db.flush()
    audit.record(
        db,
        actor,
        AuditAction.CREATE,
        "academic_year",
        target.id,
        f"Copied the class structure of {source.name} to {target.name}: "
        f"{len(created)} section(s) created, {skipped} already there",
        {
            "sections": [None, created],
            "class_teachers": [None, class_teachers],
            "assignments": [None, assignments],
        },
    )
    return CopyResult(
        created=created, skipped=skipped, class_teachers=class_teachers, assignments=assignments
    )


# --- preview ----------------------------------------------------------------------------------


class _Context:
    """Everything the preview and the apply need, loaded in a fixed number of queries."""

    def __init__(self, db: Session, source: AcademicYear, target: AcademicYear) -> None:
        self.source, self.target = source, target
        self.sections = _sections(db, source.id)
        self.target_sections = _sections(db, target.id)
        levels = [g.level_number for g in db.scalars(select(GradeLevel))]
        self.last_level = max(levels) if levels else None
        ids = [s.id for s in self.sections]
        self.enrollments: dict[int, list[Enrollment]] = defaultdict(list)
        for e in db.scalars(
            select(Enrollment)
            .where(
                Enrollment.section_id.in_(ids),
                Enrollment.status.in_([EnrollmentStatus.ACTIVE, EnrollmentStatus.COMPLETED]),
            )
            .options(selectinload(Enrollment.student))
            .order_by(Enrollment.roll_no.asc().nulls_last(), Enrollment.id)
        ):
            self.enrollments[e.section_id].append(e)
        self.results = {
            r.enrollment_id: r
            for r in db.scalars(select(AnnualResult).where(AnnualResult.section_id.in_(ids)))
        }
        self.finalized = {
            section_id
            for (section_id,) in db.execute(
                select(AnnualResult.section_id)
                .where(AnnualResult.section_id.in_(ids), AnnualResult.finalized_at.is_not(None))
                .distinct()
            )
        }
        student_ids = [e.student_id for es in self.enrollments.values() for e in es]
        self.enrolled_in_target = set(
            db.scalars(
                select(Enrollment.student_id).where(
                    Enrollment.academic_year_id == target.id,
                    Enrollment.student_id.in_(student_ids),
                )
            )
        )

    def candidates(self, level: int) -> list[tuple[int, str]]:
        return [(s.id, s.name) for s in self.target_sections if s.grade_level.level_number == level]

    def default(self, section: Section, e: Enrollment) -> tuple[Action, str | None]:
        if e.student_id in self.enrolled_in_target:
            return Action.NONE, "already_enrolled"
        if e.student.status == StudentStatus.GRADUATED:
            return Action.NONE, "already_graduated"
        result = self.results.get(e.id)
        action, reason = rules.decide(
            result.outcome.value if result else None,
            result.final_outcome.value if result and result.final_outcome else None,
            last_grade=section.grade_level.level_number == self.last_level,
        )
        return action, reason.value if reason else None


def preview(db: Session, *, source: AcademicYear, target_year_id: int) -> RolloverPreview:
    """Per source section: each student's effective outcome, proposed action and target."""
    target = _years(db, source, target_year_id)
    ctx = _Context(db, source, target)
    sections = []
    for section in ctx.sections:
        level = section.grade_level.level_number
        promote_to = rules.suggest_section(section.name, ctx.candidates(level + 1))
        retain_in = rules.suggest_section(section.name, ctx.candidates(level))
        students = []
        for e in ctx.enrollments[section.id]:
            action, reason = ctx.default(section, e)
            result = ctx.results.get(e.id)
            students.append(
                PreviewStudent(
                    enrollment_id=e.id,
                    student_id=e.student_id,
                    name=student_name(e.student),
                    roll_no=e.roll_no,
                    outcome=rules.effective_outcome(
                        result.outcome.value if result else None,
                        result.final_outcome.value if result and result.final_outcome else None,
                    ),
                    action=action,
                    reason=reason,
                    target_section_id=(
                        promote_to
                        if action == Action.PROMOTE
                        else retain_in
                        if action == Action.RETAIN
                        else None
                    ),
                )
            )
        sections.append(
            PreviewSection(
                section_id=section.id,
                section_name=section.name,
                grade_level_name=section.grade_level.name,
                finalized=section.id in ctx.finalized,
                has_results=any(e.id in ctx.results for e in ctx.enrollments[section.id]),
                last_grade=level == ctx.last_level,
                promote_section_id=promote_to,
                retain_section_id=retain_in,
                students=students,
            )
        )
    return RolloverPreview(source_year_id=source.id, target_year_id=target.id, sections=sections)


# --- apply ------------------------------------------------------------------------------------


def apply(db: Session, *, actor: User, source: AcademicYear, data: RolloverApply) -> RolloverResult:
    """Move the listed sections' students to the target year, all or nothing.

    Checks first, writes after: a section whose results are not final needs `allow_unfinalised`
    (409 `results_not_final`, `details.sections`); every target section must be in the target
    year (422 `other_year`) and of the right grade (422 `wrong_grade`); a student to promote or
    retain needs a target (422 `missing_target`) whose gender fits (422 `gender_mismatch`).
    Students already in the target year, or already graduated, are skipped; conditional
    students without a final outcome are listed as unresolved and not moved.
    """
    target = _years(db, source, data.target_year_id)
    ensure_year_open(source)
    ensure_year_open(target)
    ctx = _Context(db, source, target)
    by_id = {s.id: s for s in ctx.sections}
    target_by_id = {s.id: s for s in ctx.target_sections}
    errors: list[dict[str, str]] = []
    plans = {}
    for index, plan in enumerate(data.sections):
        section = by_id.get(plan.section_id)
        if section is None:
            errors.append({"field": f"sections.{index}.section_id", "code": "other_year"})
            continue
        plans[section.id] = plan
        level = section.grade_level.level_number
        for field, wanted in (("promote_section_id", level + 1), ("retain_section_id", level)):
            chosen = getattr(plan, field)
            if chosen is None:
                continue
            if chosen not in target_by_id:
                errors.append({"field": f"sections.{index}.{field}", "code": "other_year"})
            elif target_by_id[chosen].grade_level.level_number != wanted:
                errors.append({"field": f"sections.{index}.{field}", "code": "wrong_grade"})
    blocked = [
        _label(by_id[i])
        for i, plan in plans.items()
        if i not in ctx.finalized and not plan.allow_unfinalised
    ]
    if errors:
        raise ValidationFailed(errors)
    if blocked:
        raise Conflict(
            "The results of these sections are not final.",
            code="results_not_final",
            details={"sections": blocked},
        )

    overrides: dict[int, StudentOverride] = {o.enrollment_id: o for o in data.students}
    listed = {e.id for i in plans for e in ctx.enrollments[i]}
    for index, o in enumerate(data.students):
        if o.enrollment_id not in listed:
            errors.append({"field": f"students.{index}.enrollment_id", "code": "not_listed"})
    moves: list[tuple[Enrollment, Action, Section | None]] = []
    skipped: list[RolloverStudent] = []
    unresolved: list[RolloverStudent] = []
    not_moved = 0
    for section_id, plan in plans.items():
        section = by_id[section_id]
        level = section.grade_level.level_number
        for e in ctx.enrollments[section_id]:
            action, reason = ctx.default(section, e)
            if reason in ("already_enrolled", "already_graduated"):
                skipped.append(
                    RolloverStudent(enrollment_id=e.id, name=student_name(e.student), reason=reason)
                )
                continue
            override = overrides.get(e.id)
            if override is not None:
                action = override.action
            elif reason == Reason.UNRESOLVED.value:
                unresolved.append(
                    RolloverStudent(enrollment_id=e.id, name=student_name(e.student), reason=reason)
                )
                continue
            if action == Action.NONE:
                not_moved += 1
                continue
            to: Section | None = None
            if action in (Action.PROMOTE, Action.RETAIN):
                chosen = (override.target_section_id if override else None) or (
                    plan.promote_section_id if action == Action.PROMOTE else plan.retain_section_id
                )
                wanted = level + 1 if action == Action.PROMOTE else level
                to = target_by_id.get(chosen) if chosen else None
                field = f"students.{e.id}"
                if to is None:
                    errors.append({"field": field, "code": "missing_target"})
                    continue
                if to.grade_level.level_number != wanted:
                    errors.append({"field": field, "code": "wrong_grade"})
                    continue
                if not gender_fits(e.student, to):
                    errors.append({"field": field, "code": "gender_mismatch"})
                    continue
            moves.append((e, action, to))
    if errors:
        raise ValidationFailed(errors)

    counts = {Action.PROMOTE: 0, Action.RETAIN: 0, Action.GRADUATE: 0}
    for e, action, to in moves:
        if to is not None:
            enroll_promoted(
                db, actor=actor, student=e.student, section=to, enrolled_on=target.start_date
            )
        if action == Action.GRADUATE and e.student.status != StudentStatus.GRADUATED:
            change_status(
                db,
                actor=actor,
                student=e.student,
                change=StatusChange(
                    status=StudentStatus.GRADUATED,
                    date=source.end_date,
                    reason=f"Completed {by_id[e.section_id].grade_level.name}",
                ),
            )
        e.status = EnrollmentStatus.COMPLETED
        counts[action] += 1
    db.flush()
    for section_id, plan in plans.items():
        if plan.allow_unfinalised and section_id not in ctx.finalized:
            audit.record(
                db,
                actor,
                AuditAction.OVERRIDE,
                "section",
                section_id,
                f"Rolled over {_label(by_id[section_id])} although its results are not final",
            )
    summary: dict[str, Any] = {a.value: n for a, n in counts.items()}
    audit.record(
        db,
        actor,
        AuditAction.PROMOTE,
        "academic_year",
        source.id,
        f"Rolled over {source.name} to {target.name}: {counts[Action.PROMOTE]} promoted, "
        f"{counts[Action.RETAIN]} retained, {counts[Action.GRADUATE]} graduated, "
        f"{len(skipped)} skipped, {len(unresolved)} unresolved",
        {
            "moved": [None, summary],
            "skipped": [None, len(skipped)],
            "unresolved": [None, len(unresolved)],
        },
    )
    return RolloverResult(
        promoted=counts[Action.PROMOTE],
        retained=counts[Action.RETAIN],
        graduated=counts[Action.GRADUATE],
        not_moved=not_moved,
        skipped=skipped,
        unresolved=unresolved,
    )
