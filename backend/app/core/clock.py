"""The only source of the current time (CLAUDE.md rule 8).

Application code calls `now_utc()` and `today()`; never `datetime.now()` or `date.today()`.
Tests pin the time with `freeze(...)`.

The school time zone comes from the school settings (P2-01): the settings service calls
`set_school_timezone()` at start-up and whenever the setting is saved. Until then, the server
setting TIMEZONE is used (D-032).
"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from app.core.config import get_settings

_frozen_at: datetime | None = None
_school_timezone: str | None = None


def now_utc() -> datetime:
    """Current time as an aware UTC datetime."""
    if _frozen_at is not None:
        return _frozen_at
    return datetime.now(UTC)


def school_timezone() -> str:
    """The school's time zone: from school settings once loaded, else the server setting."""
    return _school_timezone or get_settings().TIMEZONE


def set_school_timezone(timezone: str | None) -> None:
    """Use `timezone` for `today()`. None goes back to the server setting."""
    if timezone is not None:
        ZoneInfo(timezone)  # raises for an unknown zone
    global _school_timezone
    _school_timezone = timezone


def today() -> date:
    """Today's date in the school time zone."""
    return now_utc().astimezone(ZoneInfo(school_timezone())).date()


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
