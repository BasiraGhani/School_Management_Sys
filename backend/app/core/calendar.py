"""Jalali (Solar Hijri) and Gregorian calendar helpers (ARCHITECTURE.md §6, D-004).

Dates are stored Gregorian. The school's calendar setting decides what "month" means for
attendance registers, fee periods and payroll; these helpers turn a (year, month) in either
calendar into Gregorian date ranges and back. Library: jdatetime.
"""

from datetime import date, timedelta
from enum import StrEnum
from typing import NamedTuple

import jdatetime


class CalendarKind(StrEnum):
    JALALI = "jalali"
    GREGORIAN = "gregorian"


class CalendarDate(NamedTuple):
    year: int
    month: int
    day: int


def to_jalali(day: date) -> CalendarDate:
    """A Gregorian date as Jalali (year, month, day)."""
    jalali = jdatetime.date.fromgregorian(date=day)
    return CalendarDate(jalali.year, jalali.month, jalali.day)


def from_jalali(year: int, month: int, day: int) -> date:
    """A Jalali date as Gregorian. Raises ValueError for a date that does not exist."""
    gregorian: date = jdatetime.date(year, month, day).togregorian()
    return gregorian


def _check_month(month: int) -> None:
    if not 1 <= month <= 12:
        raise ValueError(f"month must be 1 to 12, got {month}")


def month_range(year: int, month: int, calendar: CalendarKind | str) -> tuple[date, date]:
    """First and last Gregorian date of `month` of `year` in the given calendar."""
    _check_month(month)
    next_year, next_month = (year + 1, 1) if month == 12 else (year, month + 1)
    if CalendarKind(calendar) is CalendarKind.JALALI:
        first = from_jalali(year, month, 1)
        last = from_jalali(next_year, next_month, 1) - timedelta(days=1)
    else:
        first = date(year, month, 1)
        last = date(next_year, next_month, 1) - timedelta(days=1)
    return first, last


def period_of(day: date, calendar: CalendarKind | str) -> tuple[int, int]:
    """The (year, month) that `day` falls in, in the given calendar."""
    if CalendarKind(calendar) is CalendarKind.JALALI:
        jalali = to_jalali(day)
        return jalali.year, jalali.month
    return day.year, day.month


def school_weekday(day: date) -> int:
    """The school's day number of `day`: 0 = Saturday … 6 = Friday (as `week_days_off`)."""
    return (day.weekday() + 2) % 7
