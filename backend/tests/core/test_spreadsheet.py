"""XLSX writing (core/spreadsheet.py): typed text is never turned into a formula (P9-02)."""

import io

from openpyxl import load_workbook

from app.core.spreadsheet import workbook_bytes


def test_text_that_looks_like_a_formula_stays_text() -> None:
    data = workbook_bytes(
        "Students",
        ["Name", "Note", "Amount"],
        [['=HYPERLINK("http://x.test","click")', "=1+1", 1500], ["Ali", "", 0]],
        right_to_left=False,
    )

    sheet = load_workbook(io.BytesIO(data)).worksheets[0]
    first = [cell for cell in sheet[2]]

    assert [c.data_type for c in first] == ["s", "s", "n"]
    assert first[0].value == '=HYPERLINK("http://x.test","click")'
    assert first[2].value == 1500
