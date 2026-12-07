"""Certificates (FR-RPT-2). Services never commit.

The templates live in the settings table under a reserved key, beside the school settings
(like the logo), so editing them never touches the main settings form. Issuing renders the
chosen template in one pass: each `{{placeholder}}` becomes its value as plain text, and a
value is never read again for placeholders, so a name that contains `{{date}}` stays as typed.
The result is plain text; the frontend shows it as text, never as HTML. Each issue takes the
next certificate number and is audited; nothing else is stored.
"""

import datetime as dt

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core import audit, clock
from app.core.audit import AuditAction
from app.core.calendar import CalendarKind
from app.core.languages import Language
from app.core.spreadsheet import date_text
from app.modules.certificates.schemas import (
    PLACEHOLDER,
    CertificateIssue,
    CertificateRead,
    CertificateTemplates,
)
from app.modules.classes.models import Section
from app.modules.enrollments.models import Enrollment
from app.modules.settings.models import Setting
from app.modules.settings.service import get_school_settings, next_number
from app.modules.students.models import Student, StudentGender
from app.modules.students.service import photo_url, student_name
from app.modules.users.models import User

TEMPLATES_KEY = "_certificate_templates"  # reserved row, not part of SchoolSettings

SON_OR_DAUGHTER: dict[Language, dict[StudentGender, str]] = {
    Language.EN: {StudentGender.MALE: "son", StudentGender.FEMALE: "daughter"},
    Language.FA: {StudentGender.MALE: "پسر", StudentGender.FEMALE: "دختر"},
    Language.PS: {StudentGender.MALE: "زوی", StudentGender.FEMALE: "لور"},
}
_PERSIAN_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def get_templates(db: Session) -> CertificateTemplates:
    row = db.scalars(select(Setting).where(Setting.key == TEMPLATES_KEY)).one_or_none()
    return CertificateTemplates.model_validate(row.value) if row else CertificateTemplates()


def save_templates(
    db: Session, *, actor: User, templates: CertificateTemplates
) -> CertificateTemplates:
    before = get_templates(db).model_dump(mode="json")
    after = templates.model_dump(mode="json")
    row = db.scalars(select(Setting).where(Setting.key == TEMPLATES_KEY)).one_or_none()
    if row is None:
        db.add(Setting(key=TEMPLATES_KEY, value=after))
    else:
        row.value = after
    db.flush()
    changed = audit.diff(before, after)
    if changed:
        audit.record(
            db,
            actor,
            AuditAction.UPDATE,
            "settings",
            None,
            "Changed the certificate templates",
            {"fields": [None, sorted(changed)]},
        )
    return templates


def render(template: str, values: dict[str, str]) -> str:
    """Each placeholder becomes its value, in a single pass."""
    return PLACEHOLDER.sub(lambda m: values.get(m.group(1).strip(), ""), template)


def _date(day: dt.date | None, calendar: CalendarKind, language: Language) -> str:
    text = date_text(day, calendar)
    return text.translate(_PERSIAN_DIGITS) if language in (Language.FA, Language.PS) else text


def issue(db: Session, *, actor: User, student: Student, data: CertificateIssue) -> CertificateRead:
    settings = get_school_settings(db)
    templates = get_templates(db)
    language = data.language
    # The latest enrollment: the current class, or the one the student left.
    enrollment = db.scalars(
        select(Enrollment)
        .where(Enrollment.student_id == student.id)
        .options(
            selectinload(Enrollment.section).selectinload(Section.grade_level),
            selectinload(Enrollment.academic_year),
        )
        .order_by(Enrollment.enrolled_on.desc(), Enrollment.id.desc())
        .limit(1)
    ).one_or_none()
    number = next_number(db, "certificate", template=templates.number_format)
    grade = enrollment.section.grade_level.name if enrollment else ""
    section = enrollment.section.name if enrollment else ""
    class_name = f"{grade} {section}" if enrollment else None
    left_on = (enrollment.left_on if enrollment else None) or student.status_date
    reason = (enrollment.leave_reason if enrollment else None) or student.status_reason
    values = {
        "student_name": student_name(student),
        "first_name": student.first_name,
        "last_name": student.last_name or "",
        "father_name": student.father_name,
        "grandfather_name": student.grandfather_name or "",
        "son_or_daughter": SON_OR_DAUGHTER[language][student.gender],
        "admission_no": student.admission_no,
        "date_of_birth": _date(student.date_of_birth, settings.calendar, language),
        "admission_date": _date(student.admission_date, settings.calendar, language),
        "grade": grade,
        "section": section,
        "class": class_name or "",
        "academic_year": enrollment.academic_year.name if enrollment else "",
        "enrolled_on": _date(
            enrollment.enrolled_on if enrollment else None, settings.calendar, language
        ),
        "left_on": _date(left_on, settings.calendar, language),
        "leave_reason": reason or "",
        "school_name": settings.school_name,
        "certificate_no": number,
        "date": _date(clock.today(), settings.calendar, language),
    }
    template = getattr(templates, data.kind.value)
    body = render(getattr(template, language.value), values)
    audit.record(
        db,
        actor,
        AuditAction.GENERATE,
        "student",
        student.id,
        f"Issued {data.kind.value} certificate {number} for {values['student_name']}",
        {
            "certificate_no": [None, number],
            "kind": [None, data.kind.value],
            "language": [None, language.value],
        },
    )
    return CertificateRead(
        certificate_no=number,
        kind=data.kind,
        language=language,
        issued_on=clock.today(),
        issued_by=actor.full_name,
        student_id=student.id,
        student_name=values["student_name"],
        father_name=student.father_name,
        admission_no=student.admission_no,
        class_name=class_name,
        photo_url=photo_url(student),
        body=body,
    )
