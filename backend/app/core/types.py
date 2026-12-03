"""Portable column types (ARCHITECTURE.md §5)."""

from datetime import UTC, datetime
from enum import StrEnum

from sqlalchemy import DateTime, Dialect, Enum
from sqlalchemy.types import TypeDecorator


class UTCDateTime(TypeDecorator[datetime]):
    """Time-zone-aware UTC datetime that behaves the same on SQLite and PostgreSQL.

    Rejects naive values on write, stores UTC, and re-attaches UTC on read
    (SQLite drops time-zone information).
    """

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("UTCDateTime requires a time-zone-aware datetime")
        return value.astimezone(UTC)

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)


def str_enum[E: StrEnum](enum_cls: type[E], length: int | None = None) -> Enum:
    """A string-backed enum column type: stores the member *values*, no native DB enum."""
    return Enum(
        enum_cls,
        native_enum=False,
        create_constraint=False,
        validate_strings=True,
        length=length or max(len(member.value) for member in enum_cls),
        values_callable=lambda cls: [member.value for member in cls],
    )
