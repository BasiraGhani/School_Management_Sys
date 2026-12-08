"""Backup and restore on PostgreSQL (P9-03): `pg_dump` of a school, restored with
`pg_restore` into another, empty database, with identical row counts and uploads.

Uses two throwaway databases next to the test database, so the role needs CREATEDB (the CI
service and the development container's user are superusers)."""

import shutil
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.db import create_db_engine
from app.core.permissions import Role
from app.main import create_app
from app.modules.system import backup as archive
from tests.auth.helpers import bearer, login
from tests.conftest import make_alembic_config, make_settings
from tests.documents.test_api import image, upload_photo
from tests.factories import make_user
from tests.school import populate_school

SOURCE, TARGET = "sayeq_backup_source", "sayeq_backup_target"
NOW = datetime(2026, 12, 8, tzinfo=UTC)


@pytest.fixture
def databases(database_url: str) -> Iterator[tuple[str, str]]:
    """URLs of two new, empty databases; dropped afterwards."""
    if shutil.which(make_settings().PG_DUMP) is None:
        pytest.skip("pg_dump is not installed (set PG_DUMP and PG_RESTORE to their paths)")
    admin = create_db_engine(database_url, isolation_level="AUTOCOMMIT")

    def recreate() -> None:
        with admin.connect() as connection:
            for name in (SOURCE, TARGET):
                connection.exec_driver_sql(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")
        with admin.connect() as connection:
            for name in (SOURCE, TARGET):
                connection.exec_driver_sql(f"CREATE DATABASE {name}")

    recreate()
    base = make_url(database_url)
    yield tuple(  # type: ignore[misc]
        base.set(database=name).render_as_string(hide_password=False) for name in (SOURCE, TARGET)
    )
    with admin.connect() as connection:
        for name in (SOURCE, TARGET):
            connection.exec_driver_sql(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")
    admin.dispose()


def counts(url: str) -> dict[str, int]:
    engine = create_db_engine(url)
    try:
        with engine.connect() as connection:
            return archive._counts(connection)
    finally:
        engine.dispose()


def test_a_postgresql_backup_restores_into_an_empty_database(
    databases: tuple[str, str], tmp_path: Path
) -> None:
    source, target = databases
    command.upgrade(make_alembic_config(source.replace("%", "%%")), "head")
    engine = create_db_engine(source)
    with Session(engine) as db, db.begin():
        make_user(db, username="boss", roles=[Role.ADMIN])
    engine.dispose()
    uploads, backups = tmp_path / "uploads", tmp_path / "backups"
    app = create_app(make_settings(DATABASE_URL=source, UPLOAD_DIR=uploads, BACKUP_DIR=backups))
    with TestClient(app) as client:
        h = bearer(login(client, "boss").json()["access_token"])
        students = populate_school(client, h)
        assert upload_photo(client, h, students[0], image("PNG")).status_code == 200
        taken = client.post("/api/v1/system/backups", headers=h).json()
    app.state.engine.dispose()
    assert taken["status"] == "ok", taken
    path = backups / taken["file_name"]
    manifest = archive.inspect_archive(path)
    assert manifest.database == "postgresql"
    assert manifest.tables["students"] == 2

    restored_uploads = tmp_path / "restored-uploads"
    report = archive.restore_archive(
        path, make_settings(DATABASE_URL=target, UPLOAD_DIR=restored_uploads)
    )

    assert report.mismatches == []
    assert counts(target) == manifest.tables
    assert sorted(p.name for p in restored_uploads.rglob("*") if p.is_file()) == sorted(
        p.name for p in uploads.rglob("*") if p.is_file()
    )
    app = create_app(make_settings(DATABASE_URL=target, UPLOAD_DIR=restored_uploads))
    with TestClient(app) as client:
        h = bearer(login(client, "boss").json()["access_token"])
        assert client.get("/api/v1/students", headers=h).json()["total"] == 2
        assert client.get("/api/v1/invoices", headers=h).json()["total"] == 2
        client.post("/api/v1/expense-categories", headers=h, json={"name": "Later"})
    app.state.engine.dispose()

    # Restoring again over a database in use replaces its contents.
    again = archive.restore_archive(
        path, make_settings(DATABASE_URL=target, UPLOAD_DIR=restored_uploads)
    )
    assert again.mismatches == []


def test_pg_dump_errors_are_recorded_without_the_password(
    databases: tuple[str, str], tmp_path: Path
) -> None:
    source, _ = databases
    command.upgrade(make_alembic_config(source.replace("%", "%%")), "head")
    engine = create_db_engine(source)
    settings = make_settings(
        DATABASE_URL=source, BACKUP_DIR=tmp_path / "backups", PG_DUMP="no-such-pg_dump"
    )

    with pytest.raises(archive.BackupError, match="no-such-pg_dump was not found") as failure:
        archive.create_archive(
            engine, settings, "sayeq-backup-20261208-000000.zip", app_version="x", now=NOW
        )
    engine.dispose()

    password = make_url(source).password
    assert not password or password not in str(failure.value)
    assert list((tmp_path / "backups").iterdir()) == []
