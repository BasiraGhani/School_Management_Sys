"""Copy a SQLite database into PostgreSQL (P9-01, `scripts/sqlite_to_postgres.py`).

The target must already have the schema (`alembic upgrade head`) at the same revision as the
source, and be empty. Every table of the ORM metadata is copied in foreign-key order inside one
transaction; then each table's id sequence is set past its largest id, so the next insert does
not collide; then row counts and control totals (invoice totals, payments, marks) are compared.
Nothing is written if anything goes wrong before the commit.
"""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import Connection, Engine, Integer, Table, func, insert, inspect, select, text

import app.models  # noqa: F401  (registers every table on Base.metadata)
from app.core.db import Base, create_db_engine

BATCH = 1000

# (label, table, column): sums that must match after the copy.
CONTROL_TOTALS = (
    ("invoice totals", "invoices", "total"),
    ("invoice payments", "invoices", "paid_total"),
    ("payments", "payments", "amount"),
    ("payment allocations", "payment_allocations", "amount"),
    ("marks", "marks", "marks_obtained"),
    ("expenses", "expenses", "amount"),
)


class CopyError(Exception):
    """The copy cannot start (wrong target) or its result does not match the source."""


@dataclass
class CopyReport:
    revision: str
    counts: dict[str, tuple[int, int]] = field(default_factory=dict)
    totals: dict[str, tuple[int, int]] = field(default_factory=dict)
    sequences: dict[str, int] = field(default_factory=dict)

    @property
    def mismatches(self) -> list[str]:
        return [
            f"{name}: {a} != {b}"
            for name, (a, b) in [*self.counts.items(), *self.totals.items()]
            if a != b
        ]


def _revision(connection: Connection) -> str:
    if not inspect(connection).has_table("alembic_version"):
        raise CopyError("The database has no schema; run `alembic upgrade head` first.")
    value = connection.execute(text("SELECT version_num FROM alembic_version")).scalar()
    return str(value)


def _rows(connection: Connection, table: Table) -> Iterator[list[dict[str, Any]]]:
    """The table's rows in batches, in primary-key order."""
    result = connection.execute(
        select(table).order_by(*table.primary_key.columns).execution_options(yield_per=BATCH)
    )
    for partition in result.mappings().partitions(BATCH):
        yield [dict(row) for row in partition]


def _count(connection: Connection, table: Table) -> int:
    return int(connection.execute(select(func.count()).select_from(table)).scalar_one())


def _sum(connection: Connection, table: Table, column: str) -> int:
    return int(connection.execute(select(func.coalesce(func.sum(table.c[column]), 0))).scalar_one())


def _id_tables(tables: Sequence[Table]) -> list[Table]:
    """Tables whose primary key is one integer `id` column (they have a sequence)."""
    return [
        t
        for t in tables
        if [c.name for c in t.primary_key.columns] == ["id"] and isinstance(t.c.id.type, Integer)
    ]


def copy_database(source: Engine, target: Engine) -> CopyReport:
    if target.dialect.name != "postgresql":
        raise CopyError("The target must be PostgreSQL.")
    tables = Base.metadata.sorted_tables
    with source.connect() as src, target.begin() as dst:
        revision = _revision(src)
        if _revision(dst) != revision:
            raise CopyError(
                f"The target is at revision {_revision(dst)}, the source at {revision}; "
                "upgrade both to the same revision first."
            )
        filled = [t.name for t in tables if _count(dst, t) > 0]
        if filled:
            raise CopyError(f"The target is not empty: {', '.join(filled)}.")
        report = CopyReport(revision=revision)
        for table in tables:
            for batch in _rows(src, table):
                dst.execute(insert(table), batch)
        for table in _id_tables(tables):
            # The next id is one past the largest copied (or 1 for an empty table).
            largest = dst.execute(select(func.max(table.c.id))).scalar()
            dst.execute(
                text("SELECT setval(pg_get_serial_sequence(:t, 'id'), :v, :called)"),
                {"t": table.name, "v": largest or 1, "called": largest is not None},
            )
            report.sequences[table.name] = (largest or 0) + 1
        for table in tables:
            report.counts[table.name] = (_count(src, table), _count(dst, table))
        by_name = {t.name: t for t in tables}
        for label, table_name, column in CONTROL_TOTALS:
            table = by_name[table_name]
            report.totals[label] = (_sum(src, table, column), _sum(dst, table, column))
        if report.mismatches:
            raise CopyError("The copy does not match: " + "; ".join(report.mismatches))
    return report


def copy_urls(source_url: str, target_url: str) -> CopyReport:
    source, target = create_db_engine(source_url), create_db_engine(target_url)
    try:
        return copy_database(source, target)
    finally:
        source.dispose()
        target.dispose()
