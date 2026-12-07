"""Student import and export (FR-STU-6)."""

from enum import StrEnum

from pydantic import BaseModel, Field


class DateFormat(StrEnum):
    """How dates in an import file are written (digits in any script)."""

    ISO = "iso"  # Gregorian YYYY-MM-DD
    JALALI = "jalali"  # Solar Hijri YYYY/MM/DD


class RowIssue(BaseModel):
    """A problem with one cell (error) or one row (warning). Rows count from 2: row 1 holds
    the column names, as in the spreadsheet."""

    row: int
    field: str | None = Field(description="The column, or null for the whole row.")
    code: str
    detail: dict[str, str | int] = Field(default_factory=dict)


class ImportReport(BaseModel):
    dry_run: bool
    total_rows: int
    valid_rows: int
    created: int = Field(description="Students created; 0 for a dry run or a refused file.")
    enrolled: int
    errors: list[RowIssue]
    warnings: list[RowIssue]


class ListColumn(BaseModel):
    key: str
    label: str


class StudentList(BaseModel):
    """The students of a list report, as the spreadsheet has them, for printing (P8-02)."""

    language: str
    columns: list[ListColumn]
    rows: list[list[str | int]]
    limited: bool = Field(
        description="True when there were more than 20,000 and the rest were left out."
    )
