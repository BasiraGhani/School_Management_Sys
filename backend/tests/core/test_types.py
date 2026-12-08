from datetime import UTC, datetime, timedelta, timezone
from enum import StrEnum
from pathlib import Path

import pytest
from sqlalchemy import Column, Connection, Integer, MetaData, Table, select
from sqlalchemy.exc import StatementError
from sqlalchemy.orm import Session

from app.core.db import create_db_engine
from app.core.types import UTCDateTime, str_enum
from tests.conftest import sqlite_url


class Shift(StrEnum):
    MORNING = "morning"
    AFTERNOON = "afternoon"


metadata = MetaData()
events = Table(
    "type_events",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("at", UTCDateTime),
    Column("shift", str_enum(Shift)),
)


@pytest.fixture
def connection(db_session: Session) -> Connection:
    connection = db_session.connection()
    metadata.create_all(connection)
    return connection


def test_naive_datetime_is_rejected(connection: Connection) -> None:
    naive = datetime(2026, 3, 21, 8, 0)  # noqa: DTZ001

    with pytest.raises(StatementError, match="time-zone-aware"):
        connection.execute(events.insert().values(id=1, at=naive))


def test_aware_value_is_returned_as_utc(connection: Connection) -> None:
    kabul = timezone(timedelta(hours=4, minutes=30))
    connection.execute(events.insert().values(id=1, at=datetime(2026, 3, 21, 8, 0, tzinfo=kabul)))

    stored = connection.execute(select(events.c.at)).scalar_one()

    assert stored == datetime(2026, 3, 21, 3, 30, tzinfo=UTC)
    assert stored.tzinfo == UTC


def test_sqlite_drops_time_zone_but_utc_datetime_restores_it(tmp_path: Path) -> None:
    # Its own SQLite file: this is about SQLite whatever database the suite runs on.
    engine = create_db_engine(sqlite_url(tmp_path / "types.db"))
    with engine.begin() as connection:
        metadata.create_all(connection)
        _check_sqlite_round_trip(connection)
    engine.dispose()


def _check_sqlite_round_trip(connection: Connection) -> None:
    connection.execute(events.insert().values(id=1, at=datetime(2026, 1, 1, tzinfo=UTC)))

    raw = connection.exec_driver_sql("SELECT at FROM type_events").scalar_one()
    assert "+" not in str(raw)  # stored without an offset by SQLite

    assert connection.execute(select(events.c.at)).scalar_one().tzinfo == UTC


def test_null_datetime_round_trips(connection: Connection) -> None:
    connection.execute(events.insert().values(id=1, at=None))

    assert connection.execute(select(events.c.at)).scalar_one() is None


def test_str_enum_stores_values_and_rejects_unknown(connection: Connection) -> None:
    connection.execute(events.insert().values(id=1, shift=Shift.AFTERNOON))

    raw = connection.exec_driver_sql("SELECT shift FROM type_events").scalar_one()
    assert raw == "afternoon"
    assert connection.execute(select(events.c.shift)).scalar_one() is Shift.AFTERNOON

    with pytest.raises(StatementError):
        connection.execute(events.insert().values(id=2, shift="evening"))


def test_str_enum_is_not_a_native_enum() -> None:
    column_type = str_enum(Shift)

    assert column_type.native_enum is False
    assert column_type.length == len("afternoon")
