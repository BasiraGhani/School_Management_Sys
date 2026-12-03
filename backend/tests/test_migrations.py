from pathlib import Path

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Column, Integer, MetaData, Table, inspect

from app.core.db import create_db_engine
from app.models import Base
from tests.conftest import make_alembic_config, sqlite_url


def _tables(url: str) -> set[str]:
    engine = create_db_engine(url)
    try:
        return set(inspect(engine).get_table_names())
    finally:
        engine.dispose()


def _diff(url: str, metadata: MetaData) -> list[object]:
    engine = create_db_engine(url)
    try:
        with engine.connect() as connection:
            context = MigrationContext.configure(connection, opts={"compare_type": True})
            return list(compare_metadata(context, metadata))
    finally:
        engine.dispose()


def test_upgrade_head_then_downgrade_base_on_empty_database(tmp_path: Path) -> None:
    url = sqlite_url(tmp_path / "migrate.db")
    config = make_alembic_config(url)

    command.upgrade(config, "head")
    assert set(Base.metadata.tables) <= _tables(url)

    command.downgrade(config, "base")
    assert _tables(url) == {"alembic_version"}

    # And back up again: downgrades leave the database in a state upgrades accept.
    command.upgrade(config, "head")
    assert set(Base.metadata.tables) <= _tables(url)


def test_models_and_migrations_match(tmp_path: Path) -> None:
    """Autogenerate at head must produce no operations."""
    url = sqlite_url(tmp_path / "compare.db")
    command.upgrade(make_alembic_config(url), "head")

    assert _diff(url, Base.metadata) == []


def test_drift_between_models_and_migrations_is_detected(tmp_path: Path) -> None:
    """Proves the check above can fail: a model change without a migration shows up."""
    url = sqlite_url(tmp_path / "drift.db")
    command.upgrade(make_alembic_config(url), "head")

    drifted = MetaData(naming_convention=dict(Base.metadata.naming_convention))
    for table in Base.metadata.tables.values():
        table.to_metadata(drifted)
    Table("unmigrated", drifted, Column("id", Integer, primary_key=True))

    assert _diff(url, drifted) != []


def test_migration_history_has_a_single_head() -> None:
    script = ScriptDirectory.from_config(make_alembic_config("sqlite://"))

    assert len(script.get_heads()) == 1
