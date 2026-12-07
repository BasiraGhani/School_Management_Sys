"""Certificates: the enrollment certificate and the leaving letter (FR-RPT-2), from templates
the school edits per language. Templates are plain text with `{{placeholder}}`s; any `{{…}}`
that is not a known placeholder is refused when the templates are saved."""

import datetime as dt
import re
from enum import StrEnum
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints
from pydantic_core import PydanticCustomError

from app.core.languages import Language
from app.modules.settings.schemas import NumberFormat


class CertificateKind(StrEnum):
    ENROLLMENT = "enrollment"
    LEAVING = "leaving"


PLACEHOLDERS = (
    "student_name",
    "first_name",
    "last_name",
    "father_name",
    "grandfather_name",
    "son_or_daughter",
    "admission_no",
    "date_of_birth",
    "admission_date",
    "grade",
    "section",
    "class",
    "academic_year",
    "enrolled_on",
    "left_on",
    "leave_reason",
    "school_name",
    "certificate_no",
    "date",
)
PLACEHOLDER = re.compile(r"\{\{([^{}]*)\}\}")


def _known_placeholders(value: str) -> str:
    for match in PLACEHOLDER.finditer(value):
        name = match.group(1).strip()
        if name not in PLACEHOLDERS:
            raise PydanticCustomError(
                "unknown_placeholder",
                "Unknown placeholder {placeholder}.",
                {"placeholder": match.group(0)},
            )
    return value


Template = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=5000),
    AfterValidator(_known_placeholders),
]


class TemplateSet(BaseModel):
    """One certificate's text in each language."""

    model_config = ConfigDict(extra="forbid")

    en: Template
    fa: Template
    ps: Template


ENROLLMENT = TemplateSet(
    en=(
        "This is to certify that {{student_name}}, {{son_or_daughter}} of {{father_name}}, "
        "admission number {{admission_no}}, is a student of {{class}} at {{school_name}} in "
        "the academic year {{academic_year}}.\n\n"
        "This certificate is issued at the request of the student's family."
    ),
    fa=(
        "بدین وسیله تصدیق می‌شود که {{student_name}} {{son_or_daughter}} {{father_name}}، "
        "به نمبر شمولیت {{admission_no}}، در سال تعلیمی {{academic_year}} شاگرد صنف "
        "{{class}} {{school_name}} می‌باشد.\n\n"
        "این تصدیق‌نامه به درخواست خانوادهٔ شاگرد صادر گردید."
    ),
    ps=(
        "په دې ډول تصدیق کېږي چې {{student_name}} د {{father_name}} {{son_or_daughter}}، د "
        "شمولیت شمېره {{admission_no}}، د {{academic_year}} تعلیمي کال کې د {{school_name}} "
        "د {{class}} ټولګي زده کوونکی دی.\n\n"
        "دا تصدیق لیک د زده کوونکي د کورنۍ په غوښتنه صادر شو."
    ),
)
LEAVING = TemplateSet(
    en=(
        "This is to certify that {{student_name}}, {{son_or_daughter}} of {{father_name}}, "
        "admission number {{admission_no}}, was a student of {{school_name}} from "
        "{{admission_date}} and left {{class}} on {{left_on}}.\n\n"
        "Reason for leaving: {{leave_reason}}\n\n"
        "We wish the student every success."
    ),
    fa=(
        "بدین وسیله تصدیق می‌شود که {{student_name}} {{son_or_daughter}} {{father_name}}، "
        "به نمبر شمولیت {{admission_no}}، از تاریخ {{admission_date}} شاگرد {{school_name}} "
        "بوده و به تاریخ {{left_on}} از صنف {{class}} منفک گردیده است.\n\n"
        "سبب انفکاک: {{leave_reason}}\n\n"
        "برای شان موفقیت آرزو می‌کنیم."
    ),
    ps=(
        "په دې ډول تصدیق کېږي چې {{student_name}} د {{father_name}} {{son_or_daughter}}، د "
        "شمولیت شمېره {{admission_no}}، له {{admission_date}} نېټې څخه د {{school_name}} زده "
        "کوونکی و او په {{left_on}} نېټه د {{class}} له ټولګي څخه منفک شو.\n\n"
        "د منفک کېدو لامل: {{leave_reason}}\n\n"
        "ورته د بریالیتوب هیله کوو."
    ),
)


class CertificateTemplates(BaseModel):
    """The certificates' number format and texts (`GET/PUT /settings/certificate-templates`)."""

    model_config = ConfigDict(extra="forbid")

    number_format: NumberFormat = "CRT-{year}-{seq:05d}"
    enrollment: TemplateSet = Field(default_factory=lambda: ENROLLMENT.model_copy())
    leaving: TemplateSet = Field(default_factory=lambda: LEAVING.model_copy())


class CertificateIssue(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: CertificateKind
    language: Language


class CertificateRead(BaseModel):
    """An issued certificate, ready to print. `body` is plain text: show it as text."""

    certificate_no: str
    kind: CertificateKind
    language: Language
    issued_on: dt.date
    issued_by: str
    student_id: int
    student_name: str
    father_name: str
    admission_no: str
    class_name: str | None
    photo_url: str | None
    body: str
