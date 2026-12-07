"""Writing XLSX files (ARCHITECTURE.md §8: spreadsheets are written with `openpyxl`). Used by
the student export and the finance reports."""

import io
import string
from collections.abc import Iterable, Sequence
from datetime import date
from typing import Any

from fastapi import Response
from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

from app.core import clock
from app.core.calendar import CalendarKind, to_jalali

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def style_sheet(sheet: Any, columns: int, width: int = 18) -> None:
    """A bold header row, even column widths and the header frozen."""
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    for i in range(1, columns + 1):
        sheet.column_dimensions[get_column_letter(i)].width = width
    sheet.freeze_panes = "A2"


def date_text(day: date | None, calendar: CalendarKind) -> str:
    """A date as text in the school's calendar (`1405/07/18` or ISO)."""
    if day is None:
        return ""
    if calendar == CalendarKind.JALALI:
        j = to_jalali(day)
        return f"{j.year:04d}/{j.month:02d}/{j.day:02d}"
    return day.isoformat()


def workbook_bytes(
    title: str,
    headers: Sequence[str],
    rows: Iterable[Sequence[Any]],
    *,
    right_to_left: bool,
) -> bytes:
    """One sheet: a header row, then `rows`."""
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet.title = title[:31]
    sheet.sheet_view.rightToLeft = right_to_left
    sheet.append(list(headers))
    for row in rows:
        sheet.append(list(row))
    style_sheet(sheet, len(headers))
    out = io.BytesIO()
    workbook.save(out)
    return out.getvalue()


def export_filename(prefix: str) -> str:
    """`<prefix>-<today>.xlsx`, with only safe characters in the prefix."""
    allowed = set(string.ascii_letters + string.digits + "-_")
    safe = "".join(c for c in prefix if c in allowed) or "export"
    return f"{safe}-{clock.today().isoformat()}.xlsx"


def xlsx_response(data: bytes, filename: str) -> Response:
    return Response(
        content=data,
        media_type=XLSX,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
