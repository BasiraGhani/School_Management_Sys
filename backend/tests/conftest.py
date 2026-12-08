"""Shared fixtures.

- One SQLite database per test session, built by running the Alembic migrations.
- Each test runs inside a transaction that is rolled back afterwards; the app's `get_db`
  is overridden to use that same session, and its commits become savepoint releases.
- `frozen_clock` pins `clock.now_utc()` / `clock.today()`.
- `headers` signs in one user per role and gives their Authorization headers.
"""

import os
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.core import clock
from app.core.config import Settings
from app.core.db import create_db_engine, get_db, unit_of_work
from app.core.permissions import Role
from app.main import create_app
from tests.auth.helpers import bearer, login
from tests.factories import make_user

BACKEND_DIR = Path(__file__).resolve().parent.parent

# 08:00 in Kabul on 1405-01-01 (Nowruz).
DEFAULT_TEST_NOW = datetime(2026, 3, 21, 3, 30, tzinfo=UTC)


def make_settings(**overrides: object) -> Settings:
    """Settings for tests, ignoring any developer `.env` file."""
    values: dict[str, object] = {"ENV": "test"}
    values.update(overrides)
    return Settings(_env_file=None, **values)  # type: ignore[arg-type]


def make_alembic_config(database_url: str) -> Config:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    config.set_main_option("sqlalchemy.url", database_url)
    config.attributes["configure_logger"] = False
    return config


def sqlite_url(path: Path) -> str:
    return f"sqlite:///{path}"


def reset_postgres(url: str) -> None:
    """Empty a PostgreSQL test database: drop and recreate its `public` schema."""
    engine = create_db_engine(url)
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql("DROP SCHEMA IF EXISTS public CASCADE")
            connection.exec_driver_sql("CREATE SCHEMA public")
    finally:
        engine.dispose()


@pytest.fixture(scope="session")
def database_url(tmp_path_factory: pytest.TempPathFactory) -> str:
    """A fresh SQLite file, or the PostgreSQL database in `TEST_DATABASE_URL` emptied first
    (P9-01). Either way the schema is built by running the migrations."""
    url = os.environ.get("TEST_DATABASE_URL") or sqlite_url(
        tmp_path_factory.mktemp("db") / "test.db"
    )
    if not url.startswith("sqlite"):
        reset_postgres(url)
    command.upgrade(make_alembic_config(url), "head")
    return url


@pytest.fixture(scope="session")
def engine(database_url: str) -> Iterator[Engine]:
    engine = create_db_engine(database_url)
    yield engine
    engine.dispose()


@pytest.fixture
def db_session(engine: Engine) -> Iterator[Session]:
    """A session whose work is rolled back when the test ends."""
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(
        bind=connection,
        join_transaction_mode="create_savepoint",
        autoflush=False,
        expire_on_commit=False,
    )
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture
def settings(database_url: str, tmp_path: Path) -> Settings:
    return make_settings(
        DATABASE_URL=database_url,
        UPLOAD_DIR=tmp_path / "uploads",
        BACKUP_DIR=tmp_path / "backups",
    )


@pytest.fixture
def app(settings: Settings, db_session: Session) -> FastAPI:
    app = create_app(settings)

    def override_get_db() -> Iterator[Session]:
        # The same unit of work as get_db, on the test's session (commits become savepoints).
        with unit_of_work(db_session):
            yield db_session

    app.dependency_overrides[get_db] = override_get_db
    return app


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    # raise_server_exceptions=False so 500 responses can be asserted like a real client sees them.
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


@pytest.fixture
def frozen_clock() -> Iterator[Callable[[datetime], None]]:
    """Pin the clock at DEFAULT_TEST_NOW; call the returned function to move it."""
    clock.set_now(DEFAULT_TEST_NOW)
    yield clock.set_now
    clock.reset()


@pytest.fixture(autouse=True)
def _real_clock() -> Iterator[None]:
    """Make sure no test leaves the clock frozen, or a school time zone set, for the next one."""
    yield
    clock.reset()
    clock.set_school_timezone(None)


@pytest.fixture
def headers(client: TestClient, db_session: Session) -> dict[Role, dict[str, str]]:
    """Signed-in headers for one user per role (usernames `as-admin`, `as-teacher`, ...)."""
    result = {}
    for role in Role:
        make_user(db_session, username=f"as-{role.value}", roles=[role])
        result[role] = bearer(login(client, f"as-{role.value}").json()["access_token"])
    return result
