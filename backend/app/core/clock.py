"""The only source of the current time (CLAUDE.md rule 8).

Application code calls `now_utc()` and `today()`; never `datetime.now()` or `date.today()`.
Tests pin the time with `freeze(...)`.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from app.core.config import get_settings

_frozen_at: datetime | None = None


def now_utc() -> datetime:
    """Current time as an aware UTC datetime."""
    if _frozen_at is not None:
        return _frozen_at
    return datetime.now(UTC)


def today() -> date:
    """Today's date in the configured school time zone."""
    return now_utc().astimezone(ZoneInfo(get_settings().TIMEZONE)).date()


def set_now(at: datetime) -> None:
    """Pin the clock to `at` until `reset()` is called. `at` must be time-zone aware."""
    if at.tzinfo is None or at.utcoffset() is None:
        raise ValueError("clock time must be time-zone aware")
    global _frozen_at
    _frozen_at = at.astimezone(UTC)


def reset() -> None:
    """Return the clock to real time."""
    global _frozen_at
    _frozen_at = None


@contextmanager
def freeze(at: datetime) -> Iterator[None]:
    """Pin the clock to `at` for the duration of the block."""
    set_now(at)
    try:
        yield
    finally:
        reset()
