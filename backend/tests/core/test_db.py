from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic import command
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Column, ForeignKey, Integer, MetaData, String, Table, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from app.core.db import Base, DbSession, TimestampMixin, create_db_engine
from app.core.errors import Conflict
from app.core.sequences import SequenceCounter, next_sequence
from app.main import create_app
from tests.conftest import make_alembic_config, make_settings, sqlite_url


def test_sqlite_pragmas_are_set_on_every_connection(tmp_path: Path) -> None:
    # Its own SQLite file: this is about SQLite whatever database the suite runs on.
    engine = create_db_engine(sqlite_url(tmp_path / "pragmas.db"))
    with engine.connect() as connection:
        assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
        assert connection.exec_driver_sql("PRAGMA journal_mode").scalar() == "wal"
    engine.dispose()


def test_dangling_foreign_key_is_rejected_on_sqlite(db_session: Session) -> None:
    connection = db_session.connection()
    metadata = MetaData()
    parent = Table("fk_parent", metadata, Column("id", Integer, primary_key=True))
    child = Table(
        "fk_child",
        metadata,
        Column("id", Integer, primary_key=True),
        Column("parent_id", ForeignKey("fk_parent.id", ondelete="RESTRICT"), index=True),
    )
    metadata.create_all(connection)
    connection.execute(parent.insert().values(id=1))
    connection.execute(child.insert().values(id=1, parent_id=1))

    with pytest.raises(IntegrityError), connection.begin_nested():
        connection.execute(child.insert().values(id=2, parent_id=999))


def test_database_errors_do_not_reveal_parameter_values(db_session: Session) -> None:
    db_session.add(SequenceCounter(key="secret-value-123", next_value=1))
    db_session.flush()

    with pytest.raises(IntegrityError) as excinfo, db_session.begin_nested():
        db_session.add(SequenceCounter(key="secret-value-123", next_value=1))
        db_session.flush()

    assert "secret-value-123" not in str(excinfo.value)
    # Nor in the driver's own exception, which a logged traceback prints as the cause.
    assert "secret-value-123" not in str(excinfo.value.orig)
    assert "secret-value-123" not in str(excinfo.value.__cause__)


def test_naming_convention_names_constraints() -> None:
    table = Base.metadata.tables["sequences"]
    names = {constraint.name for constraint in table.constraints}

    assert {"pk_sequences", "uq_sequences_key"} <= names


class _TimestampBase(DeclarativeBase):
    """Separate metadata so this test model never reaches the real migrations."""


class _Stamped(TimestampMixin, _TimestampBase):
    __tablename__ = "stamped"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(20))


def test_timestamp_mixin_uses_clock(
    db_session: Session, frozen_clock: Callable[[datetime], None]
) -> None:
    _TimestampBase.metadata.create_all(db_session.connection())
    created = datetime(2026, 3, 21, 3, 30, tzinfo=UTC)
    later = datetime(2026, 3, 22, 5, 0, tzinfo=UTC)

    frozen_clock(created)
    row = _Stamped(name="a")
    db_session.add(row)
    db_session.flush()
    assert (row.created_at, row.updated_at) == (created, created)

    frozen_clock(later)
    row.name = "b"
    db_session.flush()
    db_session.expire(row)
    assert (row.created_at, row.updated_at) == (created, later)


# --- next_sequence ----------------------------------------------------------------------


def test_next_sequence_counts_from_one_per_key(db_session: Session) -> None:
    assert [next_sequence(db_session, "admission") for _ in range(3)] == [1, 2, 3]
    assert next_sequence(db_session, "receipt") == 1
    assert next_sequence(db_session, "admission") == 4


def test_rolled_back_work_does_not_consume_a_number(db_session: Session) -> None:
    assert next_sequence(db_session, "invoice") == 1

    savepoint = db_session.begin_nested()
    assert next_sequence(db_session, "invoice") == 2
    savepoint.rollback()

    assert next_sequence(db_session, "invoice") == 2


def test_rolled_back_first_use_does_not_create_the_counter(db_session: Session) -> None:
    savepoint = db_session.begin_nested()
    assert next_sequence(db_session, "staff") == 1
    savepoint.rollback()

    assert next_sequence(db_session, "staff") == 1


# --- get_db: the real unit of work, against its own database ------------------------------


@pytest.fixture
def uow_client(tmp_path: Path) -> TestClient:
    url = sqlite_url(tmp_path / "uow.db")
    command.upgrade(make_alembic_config(url), "head")
    app: FastAPI = create_app(make_settings(DATABASE_URL=url))

    @app.post("/test/sequences/{key}")
    def take_number(key: str, db: DbSession) -> int:
        return next_sequence(db, key)

    @app.post("/test/sequences/{key}/fail")
    def take_number_then_fail(key: str, db: DbSession) -> int:
        next_sequence(db, key)
        raise Conflict("Refused after taking a number.", code="test_refused")

    @app.post("/test/duplicate-on-commit")
    def duplicate_on_commit(db: DbSession) -> str:
        # autoflush is off, so the unique violation only surfaces at commit time.
        db.add(SequenceCounter(key="dup", next_value=1))
        db.add(SequenceCounter(key="dup", next_value=1))
        return "saved"

    @app.get("/test/sequences/{key}")
    def read_counter(key: str, db: DbSession) -> int | None:
        stmt = select(SequenceCounter.next_value).where(SequenceCounter.key == key)
        return db.scalar(stmt)

    return TestClient(app, raise_server_exceptions=False)


def test_get_db_commits_on_success(uow_client: TestClient) -> None:
    assert uow_client.post("/test/sequences/admission").json() == 1
    assert uow_client.post("/test/sequences/admission").json() == 2
    assert uow_client.get("/test/sequences/admission").json() == 3


def test_get_db_rolls_back_on_error(uow_client: TestClient) -> None:
    assert uow_client.post("/test/sequences/receipt").json() == 1

    failed = uow_client.post("/test/sequences/receipt/fail")
    assert failed.status_code == 409
    assert failed.json()["error"]["code"] == "test_refused"

    assert uow_client.post("/test/sequences/receipt").json() == 2


def test_failed_commit_is_reported_as_an_error_not_a_success(uow_client: TestClient) -> None:
    response = uow_client.post("/test/duplicate-on-commit")

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert uow_client.get("/test/sequences/dup").json() is None
