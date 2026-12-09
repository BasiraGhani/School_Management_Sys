"""Demo data for training and testing (FR-SYS-3, P9-06): `python -m app.cli seed-demo`.

A whole school year built through the same services the API uses, so every rule holds (running
numbers, invoice totals, allocations, audit records): the school-calendar year around the
reference date, 12 grades with two sections each, about 600 students with guardians (some
siblings share one), 40 staff with logins for the office, the cashier and every teacher, the
curriculum, teaching assignments and a timetable, attendance for the two months before the
reference date, the midterm with every sheet locked, invoices for the last three months with
payments, expenses, and the previous month's payroll, paid.

Deterministic: the same seed and reference date give the same school. Names are Dari, as the
school's default language is Dari.
"""

import datetime as dt
import random
from collections.abc import Callable
from dataclasses import dataclass, field

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

import app.models  # noqa: F401  (registers every table)
from app.core.calendar import from_jalali, period_of, school_weekday, to_jalali
from app.core.db import Base
from app.core.permissions import Role
from app.core.security import hash_password
from app.modules.academics import service as academics
from app.modules.academics.schemas import YearCreate
from app.modules.attendance import service as attendance
from app.modules.attendance.models import AttendanceStatus
from app.modules.attendance.schemas import AttendanceRecordIn, AttendanceSave
from app.modules.classes import service as classes
from app.modules.classes.models import GradeLevel, SectionGender
from app.modules.classes.schemas import SectionCreate
from app.modules.enrollments import service as enrollments
from app.modules.enrollments.schemas import EnrollmentCreate
from app.modules.exams import service as exams
from app.modules.exams.models import Exam, ExamKind
from app.modules.exams.schemas import ExamCreate
from app.modules.expenses import service as expenses
from app.modules.expenses.schemas import CategoryCreate, ExpenseCreate
from app.modules.fees import service as fees
from app.modules.fees.models import FeeType
from app.modules.fees.schemas import FeePlanSave, PlanCellIn
from app.modules.invoices import service as invoices
from app.modules.invoices.models import Invoice
from app.modules.invoices.schemas import Generate
from app.modules.marks import service as marks
from app.modules.marks.schemas import MarkIn
from app.modules.payments import service as payments
from app.modules.payments.models import PaymentMethod
from app.modules.payments.schemas import PaymentCreate
from app.modules.payroll import service as payroll
from app.modules.payroll.schemas import RunCreate, RunPay
from app.modules.results import service as results
from app.modules.settings.service import get_school_settings
from app.modules.staff import service as staff_service
from app.modules.staff.models import Staff, StaffGender, StaffType
from app.modules.staff.schemas import StaffCreate, StaffUserCreate
from app.modules.students import service as students_service
from app.modules.students.models import GuardianRelation, Student, StudentGender
from app.modules.students.schemas import GuardianCreate, GuardianLinkCreate, StudentCreate
from app.modules.subjects import service as subjects
from app.modules.subjects.schemas import CurriculumItem, SubjectCreate
from app.modules.teaching import service as teaching
from app.modules.teaching.schemas import AssignmentItem
from app.modules.timetable import service as timetable
from app.modules.timetable.schemas import EntryItem, PeriodCreate
from app.modules.users.models import User, UserRole
from app.modules.users.service import create_user

DEFAULT_SEED = 1405
DEMO_PASSWORD = "demo-school-1"

BOY_NAMES = [
    "احمد", "محمود", "عبدالله", "حمید", "فرید", "نصیر", "جاوید", "شکیب", "میلاد", "بشیر",
    "رحیم", "کریم", "یوسف", "عمر", "مصطفی", "سهیل", "ذبیح‌الله", "نوید", "فیصل", "حسیب",
    "صمیم", "وحید", "ادریس", "شفیق", "روح‌الله", "امید", "بلال", "سجاد", "طارق", "زبیر",
]  # fmt: skip
GIRL_NAMES = [
    "مریم", "زهرا", "فاطمه", "مینا", "پروانه", "ستاره", "نرگس", "لیلا", "شبنم", "فرشته",
    "هدیه", "مژگان", "نازنین", "سحر", "زینب", "رقیه", "صدف", "مهتاب", "فریبا", "نیلوفر",
    "آرزو", "شکریه", "حمیرا", "سمیرا", "ملالی", "زرغونه", "نسرین", "پریسا", "صبرینا", "یلدا",
]  # fmt: skip
FAMILY_NAMES = [
    "احمدی", "کریمی", "رحیمی", "حیدری", "محمدی", "نوری", "صدیقی", "یوسفزی", "عزیزی", "رسولی",
    "حکیمی", "قادری", "سلطانی", "امیری", "نظری", "هاشمی", "وردک", "پوپل", "ستانکزی", "بارکزی",
]  # fmt: skip
PROVINCES = ["کابل", "هرات", "بلخ", "ننگرهار", "کندهار", "بامیان", "پروان", "غزنی"]
OCCUPATIONS = ["دوکاندار", "معلم", "داکتر", "انجنیر", "دهقان", "کارمند دولت", "راننده", None]

# (name, code, weekly periods in grades 1-6, weekly periods in grades 7-12); 0: not taught.
SUBJECTS = [
    ("دری", "DARI", 6, 4),
    ("پښتو", "PASHTO", 4, 3),
    ("ریاضی", "MATH", 6, 5),
    ("ساینس", "SCI", 4, 0),
    ("فزیک", "PHYS", 0, 3),
    ("کیمیا", "CHEM", 0, 3),
    ("بیولوژی", "BIO", 0, 3),
    ("تعلیمات اسلامی", "ISL", 4, 3),
    ("انگلیسی", "ENG", 3, 4),
    ("تاریخ و جغرافیه", "HIST", 3, 3),
    ("کمپیوتر", "COMP", 0, 2),
    ("رسم و هنر", "ART", 2, 0),
]
PERIOD_TIMES = [("07:30", "08:15"), ("08:15", "09:00"), ("09:00", "09:45"),
                ("10:00", "10:45"), ("10:45", "11:30"), ("11:30", "12:15")]  # fmt: skip
TUITION = {1: 1500, 2: 1500, 3: 1500, 4: 1800, 5: 1800, 6: 1800,
           7: 2200, 8: 2200, 9: 2200, 10: 2600, 11: 2600, 12: 2600}  # fmt: skip
EXPENSE_CATEGORIES = [
    ("کرایه تعمیر", 1, 45000, 45000),
    ("برق و آب", 1, 6000, 11000),
    ("لوازم دفتر", 3, 800, 4000),
    ("ترمیمات", 1, 2000, 15000),
    ("ترانسپورت", 2, 1500, 5000),
]


class DemoError(Exception):
    """The demo cannot be seeded (the database is not empty, or not migrated)."""


@dataclass
class DemoSize:
    sections_per_grade: int = 2
    students: int = 600
    staff: int = 40
    teachers: int = 32
    attendance_days: int = 60
    invoice_months: int = 3


@dataclass
class DemoReport:
    seed: int
    reference: dt.date
    counts: dict[str, int] = field(default_factory=dict)
    logins: list[tuple[str, str]] = field(default_factory=list)


def is_empty(db: Session) -> bool:
    """No academic year, student or staff member yet (users and settings may exist)."""
    from app.modules.academics.models import AcademicYear

    return not any(
        db.scalar(select(func.count()).select_from(model))
        for model in (AcademicYear, Student, Staff)
    )


KEEP = {"alembic_version", "settings"}


def erase(db: Session) -> None:
    """Delete every row except the settings: a clean school for a new demo (`--force`)."""
    for table in reversed(Base.metadata.sorted_tables):
        if table.name not in KEEP:
            db.execute(delete(table))
    # The rows are gone: forget the objects the session still holds for them.
    db.expunge_all()


def seed_demo(
    db: Session,
    *,
    seed: int = DEFAULT_SEED,
    reference: dt.date,
    size: DemoSize | None = None,
    password: str = DEMO_PASSWORD,
    progress: Callable[[str], None] = lambda _: None,
    with_results: bool = False,
) -> DemoReport:
    """Fill an empty school. The caller commits (one transaction)."""
    if not is_empty(db):
        raise DemoError("The database already has a school; use --force to erase it first.")
    builder = _Builder(db, random.Random(seed), reference, size or DemoSize(), password, progress)
    builder.with_results = with_results
    return builder.run(seed)


class _Builder:
    def __init__(
        self,
        db: Session,
        rng: random.Random,
        reference: dt.date,
        size: DemoSize,
        password: str,
        progress: Callable[[str], None],
    ) -> None:
        self.db, self.rng, self.today, self.size = db, rng, reference, size
        self.password, self.progress = password, progress
        self.report_logins: list[tuple[str, str]] = []
        self.with_results = False

    # --- helpers ----------------------------------------------------------------------------

    def _user(self, username: str, full_name: str, roles: list[Role]) -> User:
        found = self.db.scalar(select(User).where(User.username == username))
        if found is not None:
            return found
        user = create_user(
            self.db,
            username=username,
            full_name=full_name,
            password=self.password,
            roles=roles,
            must_change_password=False,
        )
        self.report_logins.append((username, ", ".join(r.value for r in roles)))
        return user

    def _school_days(self, start: dt.date, end: dt.date) -> list[dt.date]:
        off = set(get_school_settings(self.db).week_days_off)
        days, day = [], start
        while day <= end:
            if school_weekday(day) not in off:
                days.append(day)
            day += dt.timedelta(days=1)
        return days

    def _name(self, gender: str) -> str:
        return self.rng.choice(BOY_NAMES if gender == "male" else GIRL_NAMES)

    def _phone(self) -> str:
        r = self.rng
        return f"07{r.randint(0, 9)}{r.randint(0, 9)} {r.randint(100, 999)} {r.randint(100, 999)}"

    # --- the school -------------------------------------------------------------------------

    def run(self, seed: int) -> DemoReport:
        db = self.db
        admin = self.db.scalar(
            select(User).join(UserRole).where(UserRole.role == Role.ADMIN, User.is_active)
        ) or self._user("admin", "مدیر سیستم", [Role.ADMIN])
        self.actor = admin
        self._user("office", "دفتر ثبت و راجستر", [Role.REGISTRAR])
        self._user("cashier", "صندوق‌دار مکتب", [Role.ACCOUNTANT])

        self.progress("year, grades, subjects")
        classes.seed_reference(db)
        fees.seed_fee_types(db)
        jy = to_jalali(self.today).year
        start, end = from_jalali(jy, 1, 1), from_jalali(jy + 1, 1, 1) - dt.timedelta(days=1)
        self.year = academics.create_year(
            db, actor=admin, data=YearCreate(name=str(jy), start_date=start, end_date=end)
        )
        academics.set_current(db, actor=admin, year=self.year)
        self.grades = sorted(db.scalars(select(GradeLevel)), key=lambda g: g.level_number)[:12]

        subject_rows = {
            code: subjects.create_subject(db, actor=admin, data=SubjectCreate(name=name, code=code))
            for name, code, *_ in SUBJECTS
        }
        self.weekly: dict[int, dict[int, int]] = {}  # grade id -> subject id -> periods
        for grade in self.grades:
            upper = grade.level_number >= 7
            plan = {
                subject_rows[code].id: (hi if upper else lo)
                for _, code, lo, hi in SUBJECTS
                if (hi if upper else lo) > 0
            }
            self.weekly[grade.id] = plan
            subjects.replace_curriculum(
                db,
                actor=admin,
                grade=grade,
                items=[
                    CurriculumItem(subject_id=sid, sort_order=i, counts_in_total=True)
                    for i, sid in enumerate(plan, start=1)
                ],
            )

        self._sections()
        self._staff()
        self._teaching()
        self._timetable()
        self._students()
        self._attendance()
        self._midterm()
        self._fees()
        self._expenses()
        self._payroll()
        if self.with_results:
            self._results()

        counts = {
            table.name: int(db.scalar(select(func.count()).select_from(table)) or 0)
            for table in Base.metadata.sorted_tables
        }
        return DemoReport(seed=seed, reference=self.today, counts=counts, logins=self.report_logins)

    def _sections(self) -> None:
        self.sections = []
        for grade in self.grades:
            for i in range(self.size.sections_per_grade):
                gender = SectionGender(
                    "mixed" if grade.level_number <= 6 else ("boys" if i % 2 == 0 else "girls")
                )
                self.sections.append(
                    classes.create_section(
                        self.db,
                        actor=self.actor,
                        data=SectionCreate(
                            academic_year_id=self.year.id,
                            grade_level_id=grade.id,
                            name="ABCDEFGH"[i],
                            gender=gender,
                            capacity=32,
                            room=f"{grade.level_number:02d}{i + 1}",
                        ),
                    )
                )

    def _staff(self) -> None:
        self.progress("staff")
        size = self.size
        self.teachers: list[Staff] = []
        for n in range(size.staff):
            kind = (
                StaffType.TEACHER
                if n < size.teachers
                else StaffType.ADMINISTRATIVE
                if n < size.teachers + (size.staff - size.teachers) // 2
                else StaffType.SUPPORT
            )
            gender = StaffGender.FEMALE if n % 3 == 0 else StaffGender.MALE
            member = staff_service.create_staff(
                self.db,
                actor=self.actor,
                data=StaffCreate(
                    first_name=self._name(gender.value),
                    last_name=self.rng.choice(FAMILY_NAMES),
                    father_name=self._name("male"),
                    gender=gender,
                    phone=self._phone(),
                    staff_type=kind,
                    qualification="لیسانس" if kind == StaffType.TEACHER else None,
                    hire_date=self.year.start_date - dt.timedelta(days=self.rng.randint(30, 3000)),
                    base_salary={
                        StaffType.TEACHER: self.rng.choice([14000, 16000, 18000, 20000]),
                        StaffType.ADMINISTRATIVE: self.rng.choice([15000, 17000]),
                        StaffType.SUPPORT: self.rng.choice([8000, 9000]),
                    }[kind],
                ),
            )
            if kind == StaffType.TEACHER:
                self.teachers.append(member)
                username = f"teacher{len(self.teachers):02d}"
                user, _ = staff_service.create_user_for(
                    self.db,
                    actor=self.actor,
                    staff=member,
                    data=StaffUserCreate(username=username, roles=[Role.TEACHER]),
                )
                user.password_hash = hash_password(self.password)
                user.must_change_password = False
                self.report_logins.append((username, Role.TEACHER.value))

    def _teaching(self) -> None:
        """Each subject of each section gets a teacher; a teacher has one main subject and
        teaches it to several sections, with at most about 26 periods a week."""
        self.progress("teaching assignments")
        # Teachers per subject in proportion to its weekly periods across all classes.
        demand: dict[int, int] = {}
        for section in self.sections:
            for subject_id, periods in self.weekly[section.grade_level_id].items():
                demand[subject_id] = demand.get(subject_id, 0) + periods
        total = sum(demand.values())
        shares = {sid: max(1, round(len(self.teachers) * d / total)) for sid, d in demand.items()}
        while sum(shares.values()) > len(self.teachers):
            busiest = max(shares, key=lambda sid: (shares[sid], sid))
            shares[busiest] -= 1
        by_subject: dict[int, list[Staff]] = {}
        queue = list(self.teachers)
        for subject_id in sorted(shares, key=lambda sid: -demand[sid]):
            by_subject[subject_id] = [
                queue.pop(0) for _ in range(min(shares[subject_id], len(queue)))
            ]
        for leftover in queue:  # any teacher left helps the busiest subjects
            busiest = max(by_subject, key=lambda sid: demand[sid] / len(by_subject[sid]))
            by_subject[busiest].append(leftover)
        load: dict[int, int] = {t.id: 0 for t in self.teachers}
        self.assignment: dict[tuple[int, int], int] = {}  # (section, subject) -> staff
        for section in self.sections:
            items = []
            for subject_id, periods in self.weekly[section.grade_level_id].items():
                pool = by_subject.get(subject_id) or self.teachers
                teacher = min(pool, key=lambda t: (load[t.id], t.id))
                load[teacher.id] += periods
                self.assignment[(section.id, subject_id)] = teacher.id
                items.append(AssignmentItem(subject_id=subject_id, staff_id=teacher.id))
            teaching.replace_assignments(self.db, actor=self.actor, section=section, items=items)
        free = [t for t in self.teachers]
        for section in self.sections:
            mine = [tid for (sid, _), tid in self.assignment.items() if sid == section.id]
            choice = next((t for t in free if t.id in mine), None)
            if choice is not None:
                free.remove(choice)
                teaching.set_class_teacher(
                    self.db, actor=self.actor, section=section, staff_id=choice.id
                )

    def _timetable(self) -> None:
        """Fill each section's week greedily, never giving a teacher two classes at once."""
        self.progress("timetable")
        periods = [
            timetable.create_period(
                self.db,
                actor=self.actor,
                data=PeriodCreate(
                    name=f"ساعت {i}",
                    start_time=dt.time.fromisoformat(a),
                    end_time=dt.time.fromisoformat(b),
                ),
            )
            for i, (a, b) in enumerate(PERIOD_TIMES, start=1)
        ]
        off = set(get_school_settings(self.db).week_days_off)
        days = [d for d in range(7) if d not in off]
        busy: set[tuple[int, int, int]] = set()  # (staff, day, period)
        for section in self.sections:
            remaining = dict(self.weekly[section.grade_level_id])
            items = []
            for day in days:
                for period in periods:
                    candidates = [
                        sid
                        for sid, left in remaining.items()
                        if left > 0
                        and (self.assignment[(section.id, sid)], day, period.id) not in busy
                    ]
                    if not candidates:
                        continue
                    sid = max(candidates, key=lambda s: (remaining[s], -s))
                    remaining[sid] -= 1
                    busy.add((self.assignment[(section.id, sid)], day, period.id))
                    items.append(EntryItem(day_of_week=day, period_id=period.id, subject_id=sid))
            timetable.replace_timetable(self.db, actor=self.actor, section=section, items=items)

    def _students(self) -> None:
        self.progress("students and guardians")
        per_section = max(1, self.size.students // len(self.sections))
        self.enrollments: list[tuple[int, int, int]] = []  # (enrollment, student, section)
        families: list[tuple[int, str]] = []  # (guardian id, family name)
        for section in self.sections:
            level = next(g.level_number for g in self.grades if g.id == section.grade_level_id)
            for _ in range(per_section):
                gender = {
                    SectionGender.BOYS: StudentGender.MALE,
                    SectionGender.GIRLS: StudentGender.FEMALE,
                }.get(section.gender) or self.rng.choice(list(StudentGender))
                if families and self.rng.random() < 0.2:
                    guardian_id, family = self.rng.choice(families)
                    link = GuardianLinkCreate(
                        guardian_id=guardian_id, relation=GuardianRelation.FATHER
                    )
                    father = None
                else:
                    family = self.rng.choice(FAMILY_NAMES)
                    father = self._name("male")
                    link = GuardianLinkCreate(
                        guardian=GuardianCreate(
                            full_name=f"{father} {family}",
                            phone=self._phone(),
                            occupation=self.rng.choice(OCCUPATIONS),
                        ),
                        relation=GuardianRelation.FATHER,
                    )
                born = dt.date(self.today.year - 6 - level, 1, 1) + dt.timedelta(
                    days=self.rng.randint(0, 364)
                )
                student = students_service.create_student(
                    self.db,
                    actor=self.actor,
                    data=StudentCreate(
                        first_name=self._name(gender.value),
                        last_name=family,
                        father_name=father or self._name("male"),
                        gender=gender,
                        date_of_birth=born,
                        province=self.rng.choice(PROVINCES),
                        admission_date=self.year.start_date
                        - dt.timedelta(days=self.rng.choice([0, 0, 365, 730, 1095])),
                        guardians=[link],
                    ),
                )
                if father is not None:
                    primary = student.guardian_links[0].guardian_id
                    families.append((primary, family))
                enrollment = enrollments.enroll(
                    self.db,
                    actor=self.actor,
                    data=EnrollmentCreate(
                        student_id=student.id,
                        section_id=section.id,
                        enrolled_on=self.year.start_date,
                    ),
                )
                self.enrollments.append((enrollment.id, student.id, section.id))

    def _attendance(self) -> None:
        self.progress("attendance")
        start = max(self.year.start_date, self.today - dt.timedelta(days=self.size.attendance_days))
        end = self.today - dt.timedelta(days=1)
        statuses = [AttendanceStatus.PRESENT] * 46 + [
            AttendanceStatus.ABSENT,
            AttendanceStatus.ABSENT,
            AttendanceStatus.LATE,
            AttendanceStatus.SICK,
        ]
        by_section: dict[int, list[int]] = {}
        for enrollment_id, _, section_id in self.enrollments:
            by_section.setdefault(section_id, []).append(enrollment_id)
        for day in self._school_days(start, end):
            for section in self.sections:
                attendance.save_day(
                    self.db,
                    actor=self.actor,
                    section=section,
                    data=AttendanceSave(
                        date=day,
                        records=[
                            AttendanceRecordIn(enrollment_id=e, status=self.rng.choice(statuses))
                            for e in by_section.get(section.id, [])
                        ],
                    ),
                )

    def _midterm(self) -> None:
        self.progress("midterm marks")
        exam = exams.create_exam(
            self.db,
            actor=self.actor,
            data=ExamCreate(
                academic_year_id=self.year.id, name="امتحان چهارنیم‌ماهه", kind=ExamKind.MIDTERM
            ),
        )
        exams.open_exam(self.db, actor=self.actor, exam=exam)
        self.final_exam = exams.create_exam(
            self.db,
            actor=self.actor,
            data=ExamCreate(
                academic_year_id=self.year.id, name="امتحان سالانه", kind=ExamKind.FINAL
            ),
        )
        self.ability = {student: self.rng.gauss(0.68, 0.14) for _, student, _ in self.enrollments}
        self._enter_marks(exam)

    def _enter_marks(self, exam: Exam) -> None:
        """Every sheet of `exam` filled from each student's ability, submitted and locked."""
        by_section: dict[int, list[tuple[int, int]]] = {}
        for enrollment_id, student_id, section_id in self.enrollments:
            by_section.setdefault(section_id, []).append((enrollment_id, student_id))
        for section in self.sections:
            summary = marks.section_sheets(self.db, actor=self.actor, exam=exam, section=section)
            for item in summary.sheets:
                sheet = marks.get_sheet(self.db, item.id)
                rows = []
                for enrollment_id, student_id in by_section.get(section.id, []):
                    if self.rng.random() < 0.02:
                        rows.append(
                            MarkIn(enrollment_id=enrollment_id, marks_obtained=None, is_absent=True)
                        )
                        continue
                    share = min(1.0, max(0.1, self.ability[student_id] + self.rng.gauss(0, 0.08)))
                    rows.append(
                        MarkIn(
                            enrollment_id=enrollment_id,
                            marks_obtained=round(share * exam.max_marks),
                        )
                    )
                marks.save_marks(self.db, actor=self.actor, sheet=sheet, items=rows)
                marks.submit(self.db, actor=self.actor, sheet=sheet)
                marks.lock(self.db, actor=self.actor, sheet=sheet, reason=None)

    def _results(self) -> None:
        """The final exam marked, every class's results computed and finalised, and next year
        created (in planning) so promotion can be tried. Runs last, so the rest of the demo is
        the same with or without it."""
        self.progress("final marks and results")
        exams.open_exam(self.db, actor=self.actor, exam=self.final_exam)
        self._enter_marks(self.final_exam)
        for section in self.sections:
            results.compute(self.db, actor=self.actor, section=section)
            results.finalize(self.db, actor=self.actor, section=section)
        end = self.year.end_date
        jy = to_jalali(end).year + 1
        academics.create_year(
            self.db,
            actor=self.actor,
            data=YearCreate(
                name=str(jy),
                start_date=end + dt.timedelta(days=1),
                end_date=from_jalali(jy + 1, 1, 1) - dt.timedelta(days=1),
            ),
        )

    def _fees(self) -> None:
        self.progress("invoices and payments")
        tuition = self.db.scalar(select(FeeType).where(FeeType.code == "TUITION"))
        assert tuition is not None
        fees.save_fee_plan(
            self.db,
            actor=self.actor,
            data=FeePlanSave(
                academic_year_id=self.year.id,
                cells=[
                    PlanCellIn(
                        grade_level_id=g.id,
                        fee_type_id=tuition.id,
                        amount=TUITION[g.level_number],
                    )
                    for g in self.grades
                ],
            ),
        )
        calendar = get_school_settings(self.db).calendar
        year, month = period_of(self.today, calendar)
        months = []
        for back in range(self.size.invoice_months - 1, -1, -1):
            m, y = month - back, year
            while m < 1:
                m, y = m + 12, y - 1
            if from_jalali(y, m, 1) >= self.year.start_date:
                months.append((y, m))
        for y, m in months:
            first = from_jalali(y, m, 1)
            invoices.generate(
                self.db,
                actor=self.actor,
                data=Generate(period_year=y, period_month=m, due_date=first + dt.timedelta(days=9)),
            )
            # Most families pay in the month, some in part, some not yet.
            current = (y, m) == months[-1]
            for invoice in self.db.scalars(
                select(Invoice)
                .where(Invoice.period_year == y, Invoice.period_month == m)
                .order_by(Invoice.id)
            ):
                roll = self.rng.random()
                if roll < (0.45 if current else 0.12):
                    continue
                amount = invoice.total if roll > 0.25 else invoice.total // 2
                paid_on = min(self.today, first + dt.timedelta(days=self.rng.randint(0, 20)))
                payments.create(
                    self.db,
                    actor=self.actor,
                    data=PaymentCreate(
                        student_id=invoice.student_id,
                        amount=amount,
                        paid_on=paid_on,
                        method=self.rng.choice(
                            [PaymentMethod.CASH] * 6 + [PaymentMethod.BANK, PaymentMethod.HAWALA]
                        ),
                        allocations=None,
                    ),
                )
        self.months = months

    def _expenses(self) -> None:
        self.progress("expenses")
        for name, per_month, low, high in EXPENSE_CATEGORIES:
            category = expenses.create_category(
                self.db, actor=self.actor, data=CategoryCreate(name=name)
            )
            for y, m in self.months:
                first = from_jalali(y, m, 1)
                for _ in range(per_month):
                    day = min(self.today, first + dt.timedelta(days=self.rng.randint(0, 25)))
                    expenses.create_expense(
                        self.db,
                        actor=self.actor,
                        data=ExpenseCreate(
                            expense_date=day,
                            category_id=category.id,
                            amount=self.rng.randint(low // 100, high // 100) * 100,
                            description=name,
                        ),
                    )

    def _payroll(self) -> None:
        """Last month's payroll, finalised and paid (when the year already had a month)."""
        self.progress("payroll")
        if len(self.months) < 2:
            return
        y, m = self.months[-2]
        run = payroll.create_run(
            self.db, actor=self.actor, data=RunCreate(period_year=y, period_month=m)
        )
        payroll.finalize(self.db, actor=self.actor, run=run)
        paid_on = min(self.today, from_jalali(*self.months[-1], 1) + dt.timedelta(days=2))
        payroll.pay(
            self.db,
            actor=self.actor,
            run=run,
            data=RunPay(paid_on=paid_on, payment_method=PaymentMethod.BANK),
        )
