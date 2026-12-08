"""Student import from XLSX or CSV, the import template, and export to XLSX (FR-STU-6).

Import rules:
- the first row names the columns (`COLUMNS`); `first_name`, `father_name` and `gender` must
  be present; other columns may be left out; rows count from 2, as in the spreadsheet;
- digits in any script are accepted; dates are ISO Gregorian (YYYY-MM-DD) or Jalali
  (YYYY/MM/DD) as chosen, and real spreadsheet dates are always accepted; an empty
  admission date means today;
- each row is checked like `POST /students` (and `POST /enrollments` when a grade and
  section are given), plus duplicate admission numbers in the file; a guardian with the same
  phone and name as an existing one (or an earlier row) is linked, not created twice;
- warnings do not stop an import: a possible duplicate (same first name, father's name and
  date of birth) and a section over capacity (enrolled anyway, audited as over capacity);
- a file with any error stores nothing; a clean file is stored in one transaction.
"""

import csv
import io
import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from openpyxl import Workbook, load_workbook
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core import audit, clock
from app.core.audit import AuditAction
from app.core.calendar import from_jalali
from app.core.errors import ValidationFailed
from app.core.languages import Language
from app.core.permissions import Permission, permissions_for
from app.core.spreadsheet import date_text, style_sheet, workbook_bytes
from app.core.spreadsheet import export_filename as spreadsheet_filename
from app.core.text import normalize_digits, normalize_search_text
from app.modules.academics.models import AcademicYear, YearStatus
from app.modules.academics.service import get_current_year
from app.modules.classes.models import Section
from app.modules.enrollments.models import Enrollment, EnrollmentStatus
from app.modules.enrollments.schemas import EnrollmentCreate
from app.modules.enrollments.service import enroll
from app.modules.settings.service import get_school_settings
from app.modules.student_io.schemas import DateFormat, ImportReport, RowIssue
from app.modules.students.models import (
    Guardian,
    GuardianRelation,
    Student,
    StudentGender,
    StudentGuardian,
)
from app.modules.students.schemas import GuardianLinkCreate, StudentCreate
from app.modules.students.service import create_student, current_enrollments, students_query
from app.modules.users.models import User

STUDENT_COLUMNS = (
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
    "notes",
)
GUARDIAN_COLUMNS = ("guardian_name", "guardian_relation", "guardian_phone")
ENROLLMENT_COLUMNS = ("grade", "section")
COLUMNS = STUDENT_COLUMNS + GUARDIAN_COLUMNS + ENROLLMENT_COLUMNS
REQUIRED_COLUMNS = ("first_name", "father_name", "gender")
DATE_COLUMNS = ("date_of_birth", "admission_date")
MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 2000
MAX_ISSUES = 1000
EXPORT_LIMIT = 20_000

_DATE = re.compile(r"^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})$")

# Accepted spellings (compared after normalize_search_text and lower-casing).
GENDER_WORDS = {
    StudentGender.MALE: {"male", "m", "boy", "پسر", "هلک", "ذکور", "مذکر"},
    StudentGender.FEMALE: {"female", "f", "girl", "دختر", "نجلۍ", "نجلی", "اناث", "مونث"},
}
RELATION_WORDS = {
    GuardianRelation.FATHER: {"father", "پدر", "پلار"},
    GuardianRelation.MOTHER: {"mother", "مادر", "مور"},
    GuardianRelation.BROTHER: {"brother", "برادر", "ورور"},
    GuardianRelation.SISTER: {"sister", "خواهر", "خور"},
    GuardianRelation.UNCLE: {"uncle", "کاکا", "ماما", "تره"},
    GuardianRelation.GRANDFATHER: {"grandfather", "پدرکلان", "نیکه"},
    GuardianRelation.OTHER: {"other", "دیگر", "بل"},
}


def _key(text: str) -> str:
    return normalize_search_text(text).lower()


def _phone_key(phone: str) -> str:
    """A phone as digits only (and +), so "0799 000 111" and "۰۷۹۹۰۰۰۱۱۱" match."""
    return "".join(c for c in normalize_digits(phone) if c.isdigit() or c == "+")


def _lookup[E](words: dict[E, set[str]], text: str) -> E | None:
    wanted = _key(text)
    return next((value for value, names in words.items() if wanted in names), None)


# --- reading the file -------------------------------------------------------------------------

Cell = str | date


def _cell(value: object) -> Cell:
    """A spreadsheet value as text, or as a date when the cell is a real date."""
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _file_error(code: str, **detail: Any) -> ValidationFailed:
    """422 on `file`; `detail` (e.g. the missing columns) goes into the error's details."""
    error = ValidationFailed([{"field": "file", "code": code}])
    error.details.update(detail)
    return error


def _xlsx_rows(data: bytes) -> Iterator[list[object]]:
    try:
        workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception:  # openpyxl raises many kinds of errors for a damaged file
        raise _file_error("unreadable") from None
    sheet = workbook.worksheets[0]
    for row in sheet.iter_rows(values_only=True):
        yield list(row)
    workbook.close()


def _csv_rows(data: bytes) -> Iterator[list[object]]:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise _file_error("not_utf8") from None
    yield from csv.reader(io.StringIO(text))


def read_rows(data: bytes) -> list[dict[str, Cell]]:
    """The data rows as {column: value}. XLSX is recognised by content; anything else must be
    UTF-8 CSV. Raises 422 on `file` for an unusable file."""
    if not data:
        raise _file_error("required")
    if len(data) > MAX_BYTES:
        raise _file_error("file_too_large")
    if data.startswith(b"\xd0\xcf\x11\xe0"):  # the old binary .xls format
        raise _file_error("unsupported_file_type")
    raw = _xlsx_rows(data) if data.startswith(b"PK\x03\x04") else _csv_rows(data)
    header = next(raw, None)
    if header is None:
        raise _file_error("empty")
    names = [normalize_digits(str(h or "")).strip().lower() for h in header]
    missing = [c for c in REQUIRED_COLUMNS if c not in names]
    if missing:
        raise _file_error("missing_columns", columns=missing)
    known = [(i, n) for i, n in enumerate(names) if n in COLUMNS]
    rows: list[dict[str, Cell]] = []
    for values in raw:
        row = {n: _cell(values[i]) if i < len(values) else "" for i, n in known}
        if any(v != "" for v in row.values()):
            rows.append(row)
            if len(rows) > MAX_ROWS:
                raise _file_error("too_many_rows", limit=MAX_ROWS)
    if not rows:
        raise _file_error("empty")
    return rows


def parse_date(value: Cell, fmt: DateFormat) -> date:
    """A date cell: a real date, or text in the chosen format. Raises ValueError."""
    if isinstance(value, date):
        return value
    match = _DATE.match(normalize_digits(value).strip())
    if not match:
        raise ValueError(value)
    year, month, day = (int(part) for part in match.groups())
    return from_jalali(year, month, day) if fmt == DateFormat.JALALI else date(year, month, day)


# --- checking rows ----------------------------------------------------------------------------


@dataclass
class _Row:
    number: int
    data: StudentCreate | None = None
    section: Section | None = None
    guardian_key: tuple[str, str] | None = None
    errors: list[RowIssue] = field(default_factory=list)

    def error(self, column: str | None, code: str, **detail: str | int) -> None:
        self.errors.append(RowIssue(row=self.number, field=column, code=code, detail=detail))


def _column_of(loc: tuple[int | str, ...]) -> str:
    """A pydantic error location in StudentCreate → the spreadsheet column."""
    if loc and loc[0] == "guardians":
        tail = loc[2:]
        if tail[:2] == ("guardian", "phone"):
            return "guardian_phone"
        if tail[:1] == ("relation",):
            return "guardian_relation"
        return "guardian_name"
    return str(loc[0]) if loc else "row"


def _student_payload(row: _Row, cells: dict[str, Cell], fmt: DateFormat) -> dict[str, Any]:
    payload: dict[str, Any] = {}
    for column in STUDENT_COLUMNS:
        value = cells.get(column, "")
        if column in DATE_COLUMNS:
            if value == "":
                payload[column] = clock.today() if column == "admission_date" else None
                continue
            try:
                payload[column] = parse_date(value, fmt)
            except ValueError:
                row.error(column, "invalid_date")
            continue
        text = value.isoformat() if isinstance(value, date) else value
        if column == "gender":
            gender = _lookup(GENDER_WORDS, text)
            if gender is None:
                row.error(column, "required" if text == "" else "invalid_choice")
            payload[column] = gender
        elif column in REQUIRED_COLUMNS and text == "":
            row.error(column, "required")
        else:
            payload[column] = text or None
    return payload


def _guardian_payload(row: _Row, cells: dict[str, Cell]) -> list[dict[str, Any]]:
    name, relation_text, phone = (str(cells.get(c, "")) for c in GUARDIAN_COLUMNS)
    if not (name or relation_text or phone):
        return []
    relation = _lookup(RELATION_WORDS, relation_text) if relation_text else None
    if relation_text and relation is None:
        row.error("guardian_relation", "invalid_choice")
    for column, value in (("guardian_name", name), ("guardian_phone", phone)):
        if not value:
            row.error(column, "required")
    if not relation_text:
        row.error("guardian_relation", "required")
    row.guardian_key = (_phone_key(phone), _key(name))
    return [
        {
            "guardian": {"full_name": name, "phone": phone},
            "relation": relation or GuardianRelation.OTHER,
            "is_primary": True,
        }
    ]


@dataclass
class _Context:
    year: AcademicYear | None
    sections: dict[tuple[str, str], Section]
    can_enroll: bool
    taken_numbers: set[str]
    enrolled: dict[int, int]


def _context(db: Session, actor: User, year_id: int | None) -> _Context:
    year = db.get(AcademicYear, year_id) if year_id is not None else get_current_year(db)
    sections: dict[tuple[str, str], Section] = {}
    enrolled: dict[int, int] = {}
    if year is not None:
        for section in db.scalars(
            select(Section)
            .where(Section.academic_year_id == year.id)
            .options(selectinload(Section.grade_level))
        ):
            for grade in (section.grade_level.name, str(section.grade_level.level_number)):
                sections[(_key(grade), _key(section.name))] = section
        for section_id in db.scalars(
            select(Enrollment.section_id).where(
                Enrollment.academic_year_id == year.id,
                Enrollment.status == EnrollmentStatus.ACTIVE,
            )
        ):
            enrolled[section_id] = enrolled.get(section_id, 0) + 1
    return _Context(
        year=year,
        sections=sections,
        can_enroll=Permission.ENROLLMENT_MANAGE in permissions_for(actor),
        taken_numbers=set(db.scalars(select(Student.admission_no))),
        enrolled=enrolled,
    )


def _section_of(row: _Row, cells: dict[str, Cell], ctx: _Context, gender: Any) -> None:
    grade, name = (str(cells.get(c, "")) for c in ENROLLMENT_COLUMNS)
    if not grade and not name:
        return
    for column, value in (("grade", grade), ("section", name)):
        if not value:
            row.error(column, "required")
    if not (grade and name):
        return
    if not ctx.can_enroll:
        return row.error("section", "not_allowed")
    if ctx.year is None:
        return row.error("section", "no_year")
    if ctx.year.status == YearStatus.CLOSED:
        return row.error("section", "year_closed")
    section = ctx.sections.get((_key(grade), _key(name)))
    if section is None:
        return row.error("section", "not_found")
    required = {"boys": StudentGender.MALE, "girls": StudentGender.FEMALE}.get(section.gender)
    if required is not None and gender is not None and gender != required:
        return row.error("section", "gender_mismatch")
    row.section = section


def _possible_duplicates(db: Session, rows: list[_Row]) -> list[RowIssue]:
    """Rows whose first name, father's name and date of birth match a student or an earlier
    row."""
    births = {r.data.date_of_birth for r in rows if r.data and r.data.date_of_birth}
    known: dict[tuple[str, str, date], str] = {}
    if births:
        for s in db.scalars(select(Student).where(Student.date_of_birth.in_(births))):
            assert s.date_of_birth is not None
            known[(_key(s.first_name), _key(s.father_name), s.date_of_birth)] = s.admission_no
    issues: list[RowIssue] = []
    for r in rows:
        if r.data is None or r.data.date_of_birth is None:
            continue
        key = (_key(r.data.first_name), _key(r.data.father_name), r.data.date_of_birth)
        if key in known:
            issues.append(
                RowIssue(
                    row=r.number, field=None, code="possible_duplicate", detail={"of": known[key]}
                )
            )
        else:
            known[key] = f"row {r.number}"
    return issues


def check_rows(
    db: Session,
    actor: User,
    cells_by_row: list[dict[str, Cell]],
    fmt: DateFormat,
    year_id: int | None,
) -> tuple[list[_Row], list[RowIssue]]:
    """Check every row; returns the rows (with their errors) and the warnings."""
    ctx = _context(db, actor, year_id)
    rows: list[_Row] = []
    in_file: dict[str, int] = {}
    warnings: list[RowIssue] = []
    for index, cells in enumerate(cells_by_row):
        row = _Row(number=index + 2)
        payload = _student_payload(row, cells, fmt)
        payload["guardians"] = _guardian_payload(row, cells)
        if not row.errors:
            try:
                row.data = StudentCreate.model_validate(payload)
            except ValidationError as exc:
                for err in exc.errors():
                    row.error(_column_of(tuple(err["loc"])), err["type"])
        number = row.data.admission_no if row.data else None
        if number:
            if number in ctx.taken_numbers:
                row.error("admission_no", "duplicate")
            elif number in in_file:
                row.error("admission_no", "duplicate", other_row=in_file[number])
            in_file.setdefault(number, row.number)
        _section_of(row, cells, ctx, payload.get("gender"))
        if row.section is not None and not row.errors:
            count = ctx.enrolled.get(row.section.id, 0) + 1
            ctx.enrolled[row.section.id] = count
            if row.section.capacity is not None and count > row.section.capacity:
                warnings.append(
                    RowIssue(
                        row=row.number,
                        field="section",
                        code="over_capacity",
                        detail={"capacity": row.section.capacity},
                    )
                )
        rows.append(row)
    warnings.extend(_possible_duplicates(db, [r for r in rows if not r.errors]))
    warnings.sort(key=lambda w: w.row)
    return rows, warnings


# --- import -----------------------------------------------------------------------------------


def _enrolled_on(year: AcademicYear) -> date:
    """Today, kept inside the year (an import for next year enrolls from its first day)."""
    return min(max(clock.today(), year.start_date), year.end_date)


def import_students(
    db: Session,
    *,
    actor: User,
    data: bytes,
    filename: str | None,
    fmt: DateFormat,
    year_id: int | None,
    dry_run: bool,
) -> ImportReport:
    """Check the file; unless `dry_run`, store every row in this transaction. A file with any
    error stores nothing: the caller gets the report in a 422."""
    rows, warnings = check_rows(db, actor, read_rows(data), fmt, year_id)
    errors = [issue for r in rows for issue in r.errors]
    report = ImportReport(
        dry_run=dry_run,
        total_rows=len(rows),
        valid_rows=sum(1 for r in rows if not r.errors),
        created=0,
        enrolled=0,
        errors=errors[:MAX_ISSUES],
        warnings=warnings[:MAX_ISSUES],
    )
    if errors:
        if dry_run:
            return report
        rejected = ValidationFailed(
            [{"field": "file", "code": "import_rejected"}],
            message="The file has errors; nothing was imported.",
        )
        rejected.details["report"] = report.model_dump(mode="json")
        raise rejected
    if dry_run:
        return report

    # Existing guardians by (phone, name), so siblings share one guardian.
    guardians = {
        (_phone_key(g.phone), _key(g.full_name)): g.id for g in db.scalars(select(Guardian))
    }
    created = enrolled = 0
    for row in rows:
        assert row.data is not None  # rows without errors have data
        body = _link_known_guardian(db, row, guardians)
        student = create_student(db, actor=actor, data=body)
        created += 1
        if row.guardian_key and student.guardian_links:
            guardians.setdefault(row.guardian_key, student.guardian_links[0].guardian_id)
        if row.section is not None and row.section.academic_year is not None:
            enroll(
                db,
                actor=actor,
                data=EnrollmentCreate(
                    student_id=student.id,
                    section_id=row.section.id,
                    enrolled_on=_enrolled_on(row.section.academic_year),
                    force=True,  # capacity was a warning; enroll() audits it as over capacity
                ),
            )
            enrolled += 1
    audit.record(
        db,
        actor,
        AuditAction.IMPORT,
        "student",
        None,
        f"Imported {created} students from {filename or 'a file'}",
        {"students": [None, created], "enrolled": [None, enrolled]},
    )
    return report.model_copy(update={"created": created, "enrolled": enrolled})


def _link_known_guardian(
    db: Session, row: _Row, known: dict[tuple[str, str], int]
) -> StudentCreate:
    """Use an existing guardian with the same phone and name (siblings) instead of a new one."""
    assert row.data is not None
    guardian_id = known.get(row.guardian_key) if row.guardian_key else None
    if guardian_id is None or not row.data.guardians:
        return row.data
    link = row.data.guardians[0]
    return row.data.model_copy(
        update={
            "guardians": [
                GuardianLinkCreate(guardian_id=guardian_id, relation=link.relation, is_primary=True)
            ]
        }
    )


# --- template ---------------------------------------------------------------------------------

EXAMPLE = {
    "admission_no": "",
    "first_name": "احمد",
    "last_name": "کریمی",
    "father_name": "محمود",
    "grandfather_name": "رحیم",
    "name_en": "Ahmad Karimi",
    "gender": "male",
    "date_of_birth": "1392/05/14",
    "place_of_birth": "کابل",
    "tazkira_no": "",
    "phone": "0700 123 456",
    "province": "کابل",
    "district": "",
    "address": "",
    "previous_school": "",
    "admission_date": "",
    "notes": "",
    "guardian_name": "محمود کریمی",
    "guardian_relation": "father",
    "guardian_phone": "0799 123 456",
    "grade": "7",
    "section": "A",
}

INSTRUCTIONS = [
    "Row 1 names the columns; keep these names. first_name, father_name and gender are required.",
    "gender: male or female (پسر / دختر, هلک / نجلۍ are accepted).",
    "Dates: choose in the import screen whether they are Gregorian YYYY-MM-DD or Jalali "
    "YYYY/MM/DD. Persian and Arabic digits are accepted. An empty admission_date means today.",
    "admission_no: leave empty to use the next number.",
    "guardian_relation: " + ", ".join(r.value for r in GuardianRelation) + ".",
    "grade and section: optional; the grade's name or number and the section's name in the "
    "chosen academic year.",
]


def template() -> bytes:
    """An XLSX with the column names, one example row, and an instructions sheet."""
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet.title = "students"
    sheet.append(list(COLUMNS))
    sheet.append([EXAMPLE[c] for c in COLUMNS])
    style_sheet(sheet, len(COLUMNS))
    notes = workbook.create_sheet("instructions")
    for line in INSTRUCTIONS:
        notes.append([line])
    notes.column_dimensions["A"].width = 120
    out = io.BytesIO()
    workbook.save(out)
    return out.getvalue()


# --- export -----------------------------------------------------------------------------------

EXPORT_COLUMNS = (
    "admission_no",
    "first_name",
    "last_name",
    "father_name",
    "grandfather_name",
    "gender",
    "date_of_birth",
    "phone",
    "class",
    "roll_no",
    "status",
    "admission_date",
    "guardian_name",
    "guardian_phone",
)
LABELS: dict[Language, dict[str, str]] = {
    Language.EN: {
        "admission_no": "Admission no.",
        "first_name": "First name",
        "last_name": "Last name",
        "father_name": "Father's name",
        "grandfather_name": "Grandfather's name",
        "gender": "Gender",
        "date_of_birth": "Date of birth",
        "phone": "Phone",
        "class": "Class",
        "roll_no": "Roll",
        "status": "Status",
        "admission_date": "Admission date",
        "guardian_name": "Guardian",
        "guardian_phone": "Guardian's phone",
        "male": "Boy",
        "female": "Girl",
        "active": "Active",
        "suspended": "Suspended",
        "withdrawn": "Withdrawn",
        "transferred_out": "Transferred out",
        "graduated": "Graduated",
        "sheet": "Students",
    },
    Language.FA: {
        "admission_no": "شمارهٔ شمولیت",
        "first_name": "نام",
        "last_name": "تخلص",
        "father_name": "نام پدر",
        "grandfather_name": "نام پدرکلان",
        "gender": "جنسیت",
        "date_of_birth": "تاریخ تولد",
        "phone": "شمارهٔ تماس",
        "class": "صنف",
        "roll_no": "نمبر",
        "status": "وضعیت",
        "admission_date": "تاریخ شمولیت",
        "guardian_name": "سرپرست",
        "guardian_phone": "شمارهٔ تماس سرپرست",
        "male": "پسر",
        "female": "دختر",
        "active": "فعال",
        "suspended": "معطل",
        "withdrawn": "منفک",
        "transferred_out": "تبدیل‌شده",
        "graduated": "فارغ",
        "sheet": "شاگردان",
    },
    Language.PS: {
        "admission_no": "د شمولیت شمېره",
        "first_name": "نوم",
        "last_name": "تخلص",
        "father_name": "د پلار نوم",
        "grandfather_name": "د نیکه نوم",
        "gender": "جنسیت",
        "date_of_birth": "د زیږون نېټه",
        "phone": "د اړیکې شمېره",
        "class": "ټولګی",
        "roll_no": "نمبر",
        "status": "حالت",
        "admission_date": "د شمولیت نېټه",
        "guardian_name": "سرپرست",
        "guardian_phone": "د سرپرست د اړیکې شمېره",
        "male": "هلک",
        "female": "نجلۍ",
        "active": "فعال",
        "suspended": "ځنډول شوی",
        "withdrawn": "منفک",
        "transferred_out": "تبدیل شوی",
        "graduated": "فارغ",
        "sheet": "زده کوونکي",
    },
}


def _check_columns(columns: Sequence[str] | None) -> tuple[str, ...]:
    """The chosen columns in the order given (default: all); unknown ones are a 422."""
    if not columns:
        return EXPORT_COLUMNS
    unknown = [c for c in columns if c not in EXPORT_COLUMNS]
    if unknown or len(set(columns)) != len(columns):
        raise ValidationFailed([{"field": "columns", "code": "invalid_choice"}])
    return tuple(columns)


def student_rows(
    db: Session,
    *,
    language: Language | None,
    columns: Sequence[str] | None = None,
    **filters: Any,
) -> tuple[Language, list[tuple[str, str]], list[list[str | int]], bool]:
    """The filtered students as rows of the chosen columns: the language used, (key, label) of
    each column, the rows, and whether the list was cut at EXPORT_LIMIT. Labels and gender and
    status words are in `language` (default: the school's); dates in the school's calendar."""
    settings = get_school_settings(db)
    lang = language or settings.default_language
    labels = LABELS[lang]
    chosen = _check_columns(columns)
    stmt = (
        students_query(**filters)
        .options(selectinload(Student.guardian_links).selectinload(StudentGuardian.guardian))
        .limit(EXPORT_LIMIT + 1)
    )
    students = list(db.scalars(stmt))
    limited = len(students) > EXPORT_LIMIT
    students = students[:EXPORT_LIMIT]
    current = current_enrollments(db, [s.id for s in students])
    rows: list[list[str | int]] = []
    for s in students:
        enrollment = current.get(s.id)
        primary = next((link.guardian for link in s.guardian_links if link.is_primary), None)
        values: dict[str, str | int] = {
            "admission_no": s.admission_no,
            "first_name": s.first_name,
            "last_name": s.last_name or "",
            "father_name": s.father_name,
            "grandfather_name": s.grandfather_name or "",
            "gender": labels[s.gender.value],
            "date_of_birth": date_text(s.date_of_birth, settings.calendar),
            "phone": s.phone or "",
            "class": (
                f"{enrollment.grade_level_name} {enrollment.section_name}" if enrollment else ""
            ),
            "roll_no": enrollment.roll_no if enrollment and enrollment.roll_no is not None else "",
            "status": labels[s.status.value],
            "admission_date": date_text(s.admission_date, settings.calendar),
            "guardian_name": primary.full_name if primary else "",
            "guardian_phone": primary.phone if primary else "",
        }
        rows.append([values[c] for c in chosen])
    return lang, [(c, labels[c]) for c in chosen], rows, limited


def export_students(
    db: Session,
    *,
    language: Language | None,
    columns: Sequence[str] | None = None,
    **filters: Any,
) -> bytes:
    """The filtered student list as XLSX, right to left for Dari and Pashto."""
    lang, headers, rows, _ = student_rows(db, language=language, columns=columns, **filters)
    return workbook_bytes(
        LABELS[lang]["sheet"],
        [label for _, label in headers],
        rows,
        right_to_left=lang in (Language.FA, Language.PS),
    )


def export_filename() -> str:
    return spreadsheet_filename("students")
