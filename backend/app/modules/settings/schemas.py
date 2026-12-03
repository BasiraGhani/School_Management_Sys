"""Typed school settings (FR-SET-1…4). Unknown keys are rejected (`extra_forbidden`)."""

import re
import string
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationInfo,
    field_validator,
)
from pydantic_core import PydanticCustomError

from app.core.calendar import CalendarKind
from app.core.languages import Language

NUMBER_MAX_LENGTH = 30  # admission_no, staff_no, invoice_no, receipt_no columns
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _check_number_format(template: str) -> str:
    """A numbering template: text with {seq} (required) and {year}, e.g. "INV-{year}-{seq:06d}"."""
    try:
        fields = {name for _, name, _, _ in string.Formatter().parse(template) if name is not None}
        sample = template.format(seq=123456, year=1405) if fields <= {"seq", "year"} else ""
    except (ValueError, KeyError, IndexError, AttributeError):
        fields, sample = {"invalid"}, ""
    if "seq" not in fields or not fields <= {"seq", "year"}:
        raise PydanticCustomError(
            "invalid_number_format",
            "Use {seq} (required) and {year}, e.g. INV-{year}-{seq:06d}.",
        )
    if len(sample) > NUMBER_MAX_LENGTH:
        raise PydanticCustomError("number_too_long", "Numbers would be longer than 30 characters.")
    return template


NumberFormat = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=50),
    AfterValidator(_check_number_format),
]
Text = Annotated[str, StringConstraints(strip_whitespace=True)]


class NumberFormats(BaseModel):
    """Templates for running numbers (FR-SET-4); `seq` comes from `next_sequence()`."""

    model_config = ConfigDict(extra="forbid")

    admission: NumberFormat = "{seq:05d}"
    staff: NumberFormat = "S-{seq:04d}"
    invoice: NumberFormat = "INV-{year}-{seq:06d}"
    receipt: NumberFormat = "RCP-{year}-{seq:06d}"


class AssessmentSettings(BaseModel):
    """Assessment rules (FR-SET-3). Defaults are D-010 placeholders, to be confirmed."""

    model_config = ConfigDict(extra="forbid")

    midterm_max: int = Field(40, ge=1, le=1000)
    final_max: int = Field(60, ge=1, le=1000)
    subject_pass_mark: int = Field(40, ge=0)
    max_failed_subjects_for_conditional: int = Field(2, ge=0, le=50)
    max_absence_percent: int = Field(25, ge=0, le=100)
    ranking: Literal["competition"] = "competition"

    @field_validator("subject_pass_mark")
    @classmethod
    def _pass_mark_within_total(cls, value: int, info: ValidationInfo) -> int:
        midterm, final = info.data.get("midterm_max"), info.data.get("final_max")
        if midterm is not None and final is not None and value > midterm + final:
            raise PydanticCustomError(
                "pass_mark_above_max_total",
                "The pass mark is higher than the midterm and final maximums together.",
            )
        return value


class SchoolSettings(BaseModel):
    """Everything an admin can change on the settings screen (PUT /settings replaces it)."""

    model_config = ConfigDict(extra="forbid")

    # Profile (FR-SET-1). Empty until the school fills them in; nothing is hard-coded.
    school_name: Annotated[Text, Field(max_length=200)] = ""
    address: Annotated[Text, Field(max_length=500)] = ""
    phone: Annotated[Text, Field(max_length=30)] = ""
    email: Annotated[Text, Field(max_length=255)] = ""
    document_header: Annotated[Text, Field(max_length=1000)] = ""
    receipt_footer: Annotated[Text, Field(max_length=500)] = ""

    # Localisation (FR-SET-2)
    default_language: Language = Language.FA
    calendar: CalendarKind = CalendarKind.JALALI
    timezone: str = "Asia/Kabul"
    currency_code: Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")] = "AFN"
    currency_symbol: Annotated[Text, Field(min_length=1, max_length=5)] = "؋"
    week_days_off: list[Annotated[int, Field(ge=0, le=6)]] = Field(
        default_factory=lambda: [6],
        max_length=6,
        description="0 = Saturday … 6 = Friday (ARCHITECTURE.md §6).",
    )

    assessment: AssessmentSettings = Field(default_factory=AssessmentSettings)
    attendance_edit_window_days: int = Field(2, ge=0, le=30)
    number_formats: NumberFormats = Field(default_factory=NumberFormats)

    @field_validator("email")
    @classmethod
    def _email_shape(cls, value: str) -> str:
        if value and not _EMAIL.match(value):
            raise PydanticCustomError("invalid_email", "Not an email address.")
        return value

    @field_validator("timezone")
    @classmethod
    def _known_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise PydanticCustomError("unknown_timezone", "Unknown time zone.") from exc
        return value

    @field_validator("week_days_off")
    @classmethod
    def _distinct_days(cls, value: list[int]) -> list[int]:
        if len(set(value)) != len(value):
            raise PydanticCustomError("duplicate_days", "A day is listed twice.")
        return sorted(value)


class SettingsRead(SchoolSettings):
    logo_url: str | None = Field(description="Versioned URL of the logo; null when none.")


class PublicSettings(BaseModel):
    """What the sign-in page needs before anyone signs in. Nothing else (P2-01)."""

    school_name: str
    logo_url: str | None
    default_language: Language
    calendar: CalendarKind


class LogoRead(BaseModel):
    logo_url: str
