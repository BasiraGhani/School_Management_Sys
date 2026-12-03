from datetime import UTC, date, datetime, timedelta, timezone

import pytest

from app.core import clock


def test_now_utc_is_aware_utc() -> None:
    now = clock.now_utc()

    assert now.tzinfo is not None
    assert now.utcoffset() == timedelta(0)


def test_freeze_pins_now_and_restores_afterwards() -> None:
    pinned = datetime(2026, 3, 21, 8, 0, tzinfo=UTC)

    with clock.freeze(pinned):
        assert clock.now_utc() == pinned

    assert clock.now_utc() != pinned


def test_frozen_time_is_converted_to_utc() -> None:
    kabul_morning = datetime(2026, 3, 21, 8, 0, tzinfo=timezone(timedelta(hours=4, minutes=30)))

    with clock.freeze(kabul_morning):
        assert clock.now_utc() == datetime(2026, 3, 21, 3, 30, tzinfo=UTC)
        assert clock.now_utc().tzinfo == UTC


def test_freeze_rejects_naive_datetime() -> None:
    with pytest.raises(ValueError, match="aware"):
        clock.set_now(datetime(2026, 3, 21, 8, 0))  # noqa: DTZ001


def test_today_uses_school_time_zone() -> None:
    # 20:00 UTC on 20 March is 00:30 on 21 March in Kabul (UTC+4:30).
    with clock.freeze(datetime(2026, 3, 20, 20, 0, tzinfo=UTC)):
        assert clock.today() == date(2026, 3, 21)

    # 19:00 UTC is still 23:30 on 20 March in Kabul.
    with clock.freeze(datetime(2026, 3, 20, 19, 0, tzinfo=UTC)):
        assert clock.today() == date(2026, 3, 20)
