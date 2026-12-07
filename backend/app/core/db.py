"""Database engine, declarative base and the per-request unit of work (ARCHITECTURE.md §2, §5).

Each app instance owns its engine and session factory (`app.state.engine`,
`app.state.session_factory`), built from `Settings.DATABASE_URL` in `create_app()`.
Routers take a session through `DbSession`; services never commit.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Annotated, Any

from fastapi import Depends, Request
from sqlalchemy import Engine, MetaData, create_engine, event
from sqlalchemy.engine.interfaces import DBAPIConnection, ExceptionContext
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker
from sqlalchemy.pool import ConnectionPoolEntry

from app.core import clock
from app.core.errors import AppError, Conflict
from app.core.types import UTCDateTime

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class TimestampMixin:
    """`created_at` and `updated_at` in UTC, set from `clock.now_utc()`."""

    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=clock.now_utc)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime, default=clock.now_utc, onupdate=clock.now_utc
    )


def database_url(url: str) -> str:
    """`url` with PostgreSQL pointed at psycopg 3, the driver this project installs:
    `postgres://` and `postgresql://` become `postgresql+psycopg://`."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix) :]
    return url


def create_db_engine(url: str, **kwargs: Any) -> Engine:
    """Engine for `url`. On SQLite, enables foreign keys and WAL, and fixes transaction handling.

    `hide_parameters=True` keeps bound values (which may include password hashes or tokens)
    out of exception messages and therefore out of the logs (CLAUDE.md rule 26).
    """
    kwargs.setdefault("hide_parameters", True)
    engine = create_engine(database_url(url), **kwargs)
    if engine.dialect.name == "sqlite":
        _configure_sqlite(engine)
    if engine.dialect.name == "postgresql":
        _hide_error_details(engine)
    return engine


def _hide_error_details(engine: Engine) -> None:
    """PostgreSQL puts the offending values into its error text (`DETAIL:  Key (username)=(…)
    already exists`), past `hide_parameters`, and from there into tracebacks and logs
    (CLAUDE.md rule 26). Keep only the primary message, on the driver's exception and on the
    SQLAlchemy exception that wraps it; the exception types stay the same."""

    @event.listens_for(engine, "handle_error")
    def _strip_detail(context: ExceptionContext) -> None:
        original = context.original_exception
        diag = getattr(original, "diag", None)
        if diag is None or not getattr(diag, "message_detail", None):
            return
        original.args = (diag.message_primary or type(original).__name__,)
        wrapped = context.sqlalchemy_exception
        if wrapped is not None:
            name = f"{type(original).__module__}.{type(original).__name__}"
            wrapped.args = (f"({name}) {original}",)


def _configure_sqlite(engine: Engine) -> None:
    # pysqlite starts transactions lazily and silently commits around DDL, which breaks
    # SAVEPOINTs and rollback of schema changes. Take over transaction control (the recipe
    # from the SQLAlchemy SQLite dialect documentation) and set the pragmas per connection.
    @event.listens_for(engine, "connect")
    def _on_connect(dbapi_connection: DBAPIConnection, _record: ConnectionPoolEntry) -> None:
        dbapi_connection.isolation_level = None
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()

    @event.listens_for(engine, "begin")
    def _on_begin(connection: Any) -> None:
        connection.exec_driver_sql("BEGIN")


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    # expire_on_commit=False: the session closes before the response is serialised
    # (see get_db), so loaded attributes must stay readable after commit.
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


@contextmanager
def unit_of_work(session: Session) -> Iterator[Session]:
    """Commit when the block succeeds, roll back on any error.

    An AppError raised with `keep_changes=True` commits before it propagates, so work that
    must survive the error (a failed sign-in counter, revoked sessions) is saved while the
    client still gets the error response.
    """
    try:
        yield session
        session.commit()
    except AppError as exc:
        if exc.keep_changes:
            session.commit()
        else:
            session.rollback()
        raise
    except BaseException:
        session.rollback()
        raise


def delete_or_conflict(db: Session, obj: object, what: str) -> None:
    """Delete `obj`, or 409 `has_dependents` when the database refuses (ON DELETE RESTRICT).

    The delete runs in a savepoint, so the rest of the transaction survives the refusal, and
    tables added later that point at `obj` are covered without changing the caller.
    """
    try:
        with db.begin_nested():
            db.delete(obj)
            db.flush()
    except IntegrityError:
        raise Conflict(
            f"This {what} is still in use and cannot be deleted.", code="has_dependents"
        ) from None


def get_db(request: Request) -> Iterator[Session]:
    """One session per request, wrapped in `unit_of_work`."""
    factory: sessionmaker[Session] = request.app.state.session_factory
    session = factory()
    try:
        with unit_of_work(session):
            yield session
    finally:
        session.close()


# scope="function" ends the dependency (commit or rollback) before the response is sent,
# so a failed commit becomes an error response instead of a success that was never saved.
DbSession = Annotated[Session, Depends(get_db, scope="function")]
