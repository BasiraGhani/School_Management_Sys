"""The dashboard (FR-DSH-1). Every block is built only for users allowed to see it:

- enrollment: `students:read` (staff count with `staff:read`);
- attendance today across the school: `attendance:manage`;
- finance: `invoices:read`;
- academics (open exams, sheets awaiting lock): `exams:manage` or `marks:lock`;
- teacher (own classes, today's lessons, attendance not taken, sheets to submit): users with
  `attendance:mark` or `marks:enter` who teach in the current year, each list gated by its own
  permission.

So a teacher sees nothing school-wide or financial, and an accountant sees no marks. Every block
runs a fixed number of queries whatever the size of the school.
"""

import datetime as dt
from collections import defaultdict

from sqlalchemy import ColumnElement, and_, func, or_, select
from sqlalchemy.orm import Session

from app.core import clock
from app.core.calendar import period_of, school_weekday
from app.core.permissions import Permission, permissions_for
from app.core.scope import staff_id_of
from app.modules.academics.models import AcademicYear
from app.modules.academics.service import get_current_year
from app.modules.attendance.models import AttendanceSession, AttendanceStatus, StudentAttendance
from app.modules.classes.models import GradeLevel, Section
from app.modules.dashboard.schemas import (
    AcademicsBlock,
    AttendanceBlock,
    Dashboard,
    EnrollmentBlock,
    ExamBrief,
    FinanceBlock,
    GradeCount,
    RecentPayment,
    SectionBrief,
    SheetBrief,
    TaughtBrief,
    TeacherBlock,
    TodayLesson,
    YearBrief,
)
from app.modules.enrollments.models import Enrollment, EnrollmentStatus
from app.modules.exams.models import Exam, ExamKind, ExamStatus
from app.modules.invoices.models import Invoice, InvoiceStatus
from app.modules.marks.models import MarkSheet, SheetStatus
from app.modules.payments.models import Payment, PaymentStatus
from app.modules.settings.service import get_school_settings
from app.modules.staff.models import Staff, StaffStatus
from app.modules.students.models import Student, StudentGender
from app.modules.students.service import student_name
from app.modules.subjects.models import Subject
from app.modules.teaching.schemas import TaughtSection
from app.modules.teaching.service import my_teaching
from app.modules.timetable.models import Period, TimetableEntry
from app.modules.users.models import User

LIST_LIMIT = 10
OPEN_INVOICES = (InvoiceStatus.UNPAID, InvoiceStatus.PARTIAL)


def _class_name(grade: str, section: str) -> str:
    return f"{grade} {section}"


def _sections(db: Session, year: AcademicYear) -> list[tuple[int, str]]:
    """The year's sections as (id, "Grade 7 A"), by grade level and name."""
    return [
        (section_id, _class_name(grade, name))
        for section_id, name, grade in db.execute(
            select(Section.id, Section.name, GradeLevel.name)
            .join(GradeLevel, Section.grade_level_id == GradeLevel.id)
            .where(Section.academic_year_id == year.id)
            .order_by(GradeLevel.level_number, Section.name, Section.id)
        )
    ]


# --- school-wide blocks -----------------------------------------------------------------------


def _enrollment(db: Session, year: AcademicYear | None, with_staff: bool) -> EnrollmentBlock:
    grades: dict[int, GradeCount] = {}
    if year is not None:
        for grade_id, name, gender, count in db.execute(
            select(GradeLevel.id, GradeLevel.name, Student.gender, func.count())
            .select_from(Enrollment)
            .join(Student, Enrollment.student_id == Student.id)
            .join(Section, Enrollment.section_id == Section.id)
            .join(GradeLevel, Section.grade_level_id == GradeLevel.id)
            .where(
                Enrollment.academic_year_id == year.id,
                Enrollment.status == EnrollmentStatus.ACTIVE,
            )
            .group_by(GradeLevel.id, GradeLevel.name, GradeLevel.level_number, Student.gender)
            .order_by(GradeLevel.level_number)
        ):
            row = grades.setdefault(
                grade_id, GradeCount(grade_level_id=grade_id, name=name, male=0, female=0, total=0)
            )
            if gender == StudentGender.MALE:
                row.male += count
            else:
                row.female += count
            row.total += count
    staff = (
        db.scalar(select(func.count()).select_from(Staff).where(Staff.status == StaffStatus.ACTIVE))
        if with_staff
        else None
    )
    return EnrollmentBlock(
        total=sum(g.total for g in grades.values()),
        by_grade=list(grades.values()),
        staff_active=staff,
    )


def _attendance(db: Session, year: AcademicYear | None, today: dt.date) -> AttendanceBlock:
    day_off = school_weekday(today) in get_school_settings(db).week_days_off
    sections = _sections(db, year) if year is not None else []
    taken = set(
        db.scalars(
            select(AttendanceSession.section_id).where(
                AttendanceSession.section_id.in_([s for s, _ in sections]),
                AttendanceSession.date == today,
            )
        )
    )
    counts: dict[AttendanceStatus, int] = defaultdict(int)
    for status, count in db.execute(
        select(StudentAttendance.status, func.count())
        .join(StudentAttendance.session)
        .where(AttendanceSession.section_id.in_(taken), AttendanceSession.date == today)
        .group_by(StudentAttendance.status)
    ):
        counts[status] = count
    recorded = sum(counts.values())
    present = counts[AttendanceStatus.PRESENT] + counts[AttendanceStatus.LATE]
    return AttendanceBlock(
        day_off=day_off,
        sections=len(sections),
        taken=len(taken),
        recorded=recorded,
        present=present,
        present_percent_x100=(present * 10000 + recorded // 2) // recorded if recorded else None,
        not_taken=[SectionBrief(section_id=s, name=name) for s, name in sections if s not in taken][
            :LIST_LIMIT
        ],
    )


def _finance(db: Session, today: dt.date) -> FinanceBlock:
    year, month = period_of(today, get_school_settings(db).calendar)
    billed, collected = db.execute(
        select(
            func.coalesce(func.sum(Invoice.total), 0),
            func.coalesce(func.sum(Invoice.paid_total), 0),
        ).where(
            Invoice.period_year == year,
            Invoice.period_month == month,
            Invoice.status != InvoiceStatus.VOID,
        )
    ).one()
    outstanding_all = db.scalar(
        select(func.coalesce(func.sum(Invoice.total - Invoice.paid_total), 0)).where(
            Invoice.status.in_(OPEN_INVOICES)
        )
    )
    today_count, today_sum = db.execute(
        select(func.count(), func.coalesce(func.sum(Payment.amount), 0)).where(
            Payment.status == PaymentStatus.VALID, Payment.paid_on == today
        )
    ).one()
    recent = db.execute(
        select(Payment, Student)
        .join(Student, Payment.student_id == Student.id)
        .where(Payment.status == PaymentStatus.VALID)
        .order_by(Payment.id.desc())
        .limit(5)
    ).all()
    return FinanceBlock(
        period_year=year,
        period_month=month,
        billed=int(billed),
        collected=int(collected),
        outstanding=int(billed) - int(collected),
        outstanding_all=int(outstanding_all or 0),
        today_collected=int(today_sum),
        today_payments=int(today_count),
        recent_payments=[
            RecentPayment(
                id=p.id,
                receipt_no=p.receipt_no,
                student_id=s.id,
                student_name=student_name(s),
                amount=p.amount,
                paid_on=p.paid_on,
            )
            for p, s in recent
        ],
    )


def _sheet_briefs(
    db: Session, sheet_filter: ColumnElement[bool], limit: int | None
) -> list[SheetBrief]:
    stmt = (
        select(MarkSheet, Exam.name, Section.name, GradeLevel.name, Subject.name)
        .join(Exam, MarkSheet.exam_id == Exam.id)
        .join(Section, MarkSheet.section_id == Section.id)
        .join(GradeLevel, Section.grade_level_id == GradeLevel.id)
        .join(Subject, MarkSheet.subject_id == Subject.id)
        .where(sheet_filter)
        .order_by(MarkSheet.submitted_at, MarkSheet.id)
    )
    if limit is not None:
        stmt = stmt.limit(limit)
    return [
        SheetBrief(
            sheet_id=sheet.id,
            exam_id=sheet.exam_id,
            exam_name=exam,
            section_id=sheet.section_id,
            section_name=_class_name(grade, section),
            subject_id=sheet.subject_id,
            subject_name=subject,
        )
        for sheet, exam, section, grade, subject in db.execute(stmt)
    ]


def _academics(db: Session, year: AcademicYear | None) -> AcademicsBlock:
    if year is None:
        return AcademicsBlock(open_exams=[], awaiting_lock=0, awaiting=[])
    exams = db.scalars(
        select(Exam)
        .where(Exam.academic_year_id == year.id, Exam.status == ExamStatus.OPEN)
        .order_by(Exam.id)
    ).all()
    submitted = and_(Exam.academic_year_id == year.id, MarkSheet.status == SheetStatus.SUBMITTED)
    awaiting = db.scalar(
        select(func.count())
        .select_from(MarkSheet)
        .join(Exam, MarkSheet.exam_id == Exam.id)
        .where(submitted)
    )
    return AcademicsBlock(
        open_exams=[ExamBrief(id=e.id, name=e.name, kind=e.kind) for e in exams],
        awaiting_lock=awaiting or 0,
        awaiting=_sheet_briefs(db, submitted, LIST_LIMIT),
    )


# --- the teacher's own block ------------------------------------------------------------------


def _teacher(
    db: Session, user: User, year: AcademicYear, today: dt.date, granted: frozenset[Permission]
) -> TeacherBlock | None:
    mine = my_teaching(db, user, year.id)
    if mine.staff_id is None or not mine.sections:
        return None
    names = {s.section_id: _class_name(s.grade_level_name, s.section_name) for s in mine.sections}
    lessons: list[TodayLesson] = []
    if Permission.TIMETABLE_READ in granted:
        for _entry, period, section_id, subject in db.execute(
            select(TimetableEntry, Period, TimetableEntry.section_id, Subject.name)
            .join(Period, TimetableEntry.period_id == Period.id)
            .join(Subject, TimetableEntry.subject_id == Subject.id)
            .where(
                TimetableEntry.staff_id == mine.staff_id,
                TimetableEntry.academic_year_id == year.id,
                TimetableEntry.day_of_week == school_weekday(today),
            )
            .order_by(Period.start_time, Period.id)
        ):
            lessons.append(
                TodayLesson(
                    period_name=period.name,
                    start_time=period.start_time,
                    end_time=period.end_time,
                    section_id=section_id,
                    section_name=names.get(section_id, ""),
                    subject_name=subject,
                )
            )
    due: list[SectionBrief] = []
    day_off = school_weekday(today) in get_school_settings(db).week_days_off
    if Permission.ATTENDANCE_MARK in granted and not day_off:
        taken = set(
            db.scalars(
                select(AttendanceSession.section_id).where(
                    AttendanceSession.section_id.in_(names), AttendanceSession.date == today
                )
            )
        )
        due = [SectionBrief(section_id=s, name=n) for s, n in names.items() if s not in taken]
    sheets: list[SheetBrief] = []
    if Permission.MARKS_ENTER in granted:
        sheets = _sheets_to_submit(db, year, mine.sections)
    return TeacherBlock(
        sections=[
            TaughtBrief(
                section_id=s.section_id,
                name=names[s.section_id],
                is_class_teacher=s.is_class_teacher,
                subjects=[subject.code for subject in s.subjects],
            )
            for s in mine.sections
        ],
        today=lessons,
        attendance_due=due,
        sheets_to_submit=sheets,
    )


def _sheets_to_submit(
    db: Session, year: AcademicYear, sections: list[TaughtSection]
) -> list[SheetBrief]:
    """For each open midterm or final exam, each (section, subject) the teacher teaches whose
    sheet is still a draft or not yet opened; plus draft sheets of an open retake exam."""
    exams = db.scalars(
        select(Exam).where(Exam.academic_year_id == year.id, Exam.status == ExamStatus.OPEN)
    ).all()
    if not exams:
        return []
    pairs = {(s.section_id, subject.id): (s, subject) for s in sections for subject in s.subjects}
    if not pairs:
        return []
    existing = {
        (sheet.exam_id, sheet.section_id, sheet.subject_id): sheet
        for sheet in db.scalars(
            select(MarkSheet).where(
                MarkSheet.exam_id.in_([e.id for e in exams]),
                or_(
                    *[
                        and_(MarkSheet.section_id == sec, MarkSheet.subject_id == sub)
                        for sec, sub in pairs
                    ]
                ),
            )
        )
    }
    result: list[SheetBrief] = []
    for exam in exams:
        for (section_id, subject_id), (section, subject) in pairs.items():
            sheet = existing.get((exam.id, section_id, subject_id))
            if exam.kind == ExamKind.RETAKE and sheet is None:
                continue  # retake sheets exist only for the subjects someone retakes
            if sheet is None or sheet.status == SheetStatus.DRAFT:
                result.append(
                    SheetBrief(
                        sheet_id=sheet.id if sheet else None,
                        exam_id=exam.id,
                        exam_name=exam.name,
                        section_id=section_id,
                        section_name=_class_name(section.grade_level_name, section.section_name),
                        subject_id=subject_id,
                        subject_name=subject.name,
                    )
                )
    return result


# --- the whole ---------------------------------------------------------------------------------


def dashboard(db: Session, user: User) -> Dashboard:
    granted = permissions_for(user)
    today = clock.today()
    year = get_current_year(db)
    teaching = (
        _teacher(db, user, year, today, granted)
        if year is not None
        and (Permission.ATTENDANCE_MARK in granted or Permission.MARKS_ENTER in granted)
        and staff_id_of(db, user) is not None
        else None
    )
    return Dashboard(
        today=today,
        academic_year=YearBrief(id=year.id, name=year.name) if year else None,
        enrollment=(
            _enrollment(db, year, Permission.STAFF_READ in granted)
            if Permission.STUDENTS_READ in granted
            else None
        ),
        attendance=(
            _attendance(db, year, today) if Permission.ATTENDANCE_MANAGE in granted else None
        ),
        finance=_finance(db, today) if Permission.INVOICES_READ in granted else None,
        academics=(
            _academics(db, year)
            if Permission.EXAMS_MANAGE in granted or Permission.MARKS_LOCK in granted
            else None
        ),
        teacher=teaching,
    )
