"""Text helpers shared by services (FR-I18N-4, ARCHITECTURE.md §6).

`normalize_digits` and `normalize_search_text` follow the same rules as the frontend's
`src/lib/text.ts`, so a search behaves the same on both sides.
"""

import re

_LIKE_ESCAPE = "\\"
LIKE_ESCAPE = _LIKE_ESCAPE

# Persian digits (U+06F0 to U+06F9) and Arabic-Indic digits (U+0660 to U+0669) to Latin.
_DIGITS = str.maketrans(
    "".join(chr(0x06F0 + i) for i in range(10)) + "".join(chr(0x0660 + i) for i in range(10)),
    "0123456789" * 2,
)
_LETTERS = str.maketrans({"ي": "ی", "ك": "ک", "‌": None})  # ي ك ZWNJ
_SPACES = re.compile(r"\s+")


def normalize_digits(text: str) -> str:
    """Persian and Arabic digits become Latin 0 to 9. Everything else is unchanged."""
    return text.translate(_DIGITS)


def normalize_search_text(text: str) -> str:
    """Form used for searching: Latin digits, Arabic ي/ك folded to Persian ی/ک, zero-width
    non-joiner removed, whitespace collapsed and trimmed."""
    return _SPACES.sub(" ", normalize_digits(text).translate(_LETTERS)).strip()


def contains_pattern(text: str) -> str:
    """An ILIKE pattern matching `text` anywhere, with %, _ and the escape character escaped.

    Use with `.ilike(contains_pattern(q), escape=LIKE_ESCAPE)` so a search for "50%" does not
    match everything.
    """
    escaped = text.replace(_LIKE_ESCAPE, _LIKE_ESCAPE * 2).replace("%", r"\%").replace("_", r"\_")
    return f"%{escaped}%"
