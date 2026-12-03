"""Text helpers shared by services. Digit and letter normalisation for search arrive in P3-01."""

_LIKE_ESCAPE = "\\"


def contains_pattern(text: str) -> str:
    """An ILIKE pattern matching `text` anywhere, with %, _ and the escape character escaped.

    Use with `.ilike(contains_pattern(q), escape=LIKE_ESCAPE)` so a search for "50%" does not
    match everything.
    """
    escaped = text.replace(_LIKE_ESCAPE, _LIKE_ESCAPE * 2).replace("%", r"\%").replace("_", r"\_")
    return f"%{escaped}%"


LIKE_ESCAPE = _LIKE_ESCAPE
