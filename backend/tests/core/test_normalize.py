"""normalize_digits / normalize_search_text (FR-I18N-4); same cases as src/lib/text.test.ts."""

import pytest

from app.core.text import normalize_digits, normalize_search_text


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("۰۱۲۳۴۵۶۷۸۹", "0123456789"),  # Persian
        ("٠١٢٣٤٥٦٧٨٩", "0123456789"),  # Arabic-Indic
        ("0700 ۱۲۳ ٤٥٦", "0700 123 456"),
        ("abc", "abc"),
        ("", ""),
    ],
)
def test_normalize_digits(text: str, expected: str) -> None:
    assert normalize_digits(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("علي", "علی"),  # Arabic yeh → Persian yeh
        ("كريم", "کریم"),  # Arabic kaf → Persian keheh
        ("می‌خواهم", "میخواهم"),  # zero-width non-joiner removed
        ("  احمد \t  ولی\n", "احمد ولی"),  # whitespace collapsed and trimmed
        ("صنف ۷", "صنف 7"),
        ("Ahmad", "Ahmad"),  # Latin text unchanged (search is case-insensitive in SQL)
    ],
)
def test_normalize_search_text(text: str, expected: str) -> None:
    assert normalize_search_text(text) == expected


def test_normalizing_twice_changes_nothing() -> None:
    once = normalize_search_text("  علي ۱۲۳ ك  ")
    assert normalize_search_text(once) == once
