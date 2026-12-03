from datetime import date

import pytest

from app.core.calendar import CalendarKind, from_jalali, month_range, period_of, to_jalali

J, G = CalendarKind.JALALI, CalendarKind.GREGORIAN


def test_reference_conversions() -> None:
    assert from_jalali(1405, 1, 1) == date(2026, 3, 21)
    assert from_jalali(1403, 12, 30) == date(2025, 3, 20)
    assert to_jalali(date(2026, 3, 21)) == (1405, 1, 1)
    assert to_jalali(date(2025, 3, 20)) == (1403, 12, 30)


def test_a_jalali_date_that_does_not_exist_is_refused() -> None:
    with pytest.raises(ValueError):
        from_jalali(1404, 12, 30)


@pytest.mark.parametrize(
    ("year", "month", "calendar", "first", "last"),
    [
        (1405, 1, J, date(2026, 3, 21), date(2026, 4, 20)),  # Hamal 1405 (P2-01)
        (1405, 7, J, date(2026, 9, 23), date(2026, 10, 22)),  # Mizan: 30 days
        (1403, 12, J, date(2025, 2, 19), date(2025, 3, 20)),  # Hoot of a leap year: 30 days
        (1404, 12, J, date(2026, 2, 20), date(2026, 3, 20)),  # Hoot of a normal year: 29 days
        (2024, 2, G, date(2024, 2, 1), date(2024, 2, 29)),
        (2025, 2, G, date(2025, 2, 1), date(2025, 2, 28)),
        (2026, 12, G, date(2026, 12, 1), date(2026, 12, 31)),
    ],
)
def test_month_range(
    year: int, month: int, calendar: CalendarKind, first: date, last: date
) -> None:
    assert month_range(year, month, calendar) == (first, last)


def test_month_range_accepts_the_setting_string() -> None:
    assert month_range(1405, 1, "jalali") == (date(2026, 3, 21), date(2026, 4, 20))


@pytest.mark.parametrize("month", [0, 13])
def test_month_range_rejects_impossible_months(month: int) -> None:
    with pytest.raises(ValueError):
        month_range(1405, month, J)


@pytest.mark.parametrize(
    ("day", "calendar", "period"),
    [
        (date(2026, 3, 20), J, (1404, 12)),
        (date(2026, 3, 21), J, (1405, 1)),
        (date(2026, 4, 20), J, (1405, 1)),
        (date(2026, 4, 21), J, (1405, 2)),
        (date(2026, 3, 21), G, (2026, 3)),
    ],
)
def test_period_of(day: date, calendar: CalendarKind, period: tuple[int, int]) -> None:
    assert period_of(day, calendar) == period


def test_every_day_of_a_jalali_month_is_in_that_period() -> None:
    first, last = month_range(1403, 12, J)
    for offset in range((last - first).days + 1):
        assert period_of(date.fromordinal(first.toordinal() + offset), J) == (1403, 12)
