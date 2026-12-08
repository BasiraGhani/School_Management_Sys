"""Backups and the system page's information (P9-03): `/system/backups`, `/system/info`.

Run on the test database of the session (SQLite, or PostgreSQL with `pg_dump` installed). The
test's own rows are not committed, so a backup here holds the schema and the uploads; the
round trip with real data is in `test_restore.py` and `tests/postgres/test_backup.py`."""

import io
import json
import shutil
import zipfile
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import AuditAction, AuditLog
from app.core.config import Settings
from app.core.permissions import Role
from app.modules.system import service
from app.modules.system.backup import DATABASE_MEMBER, MANIFEST
from tests.auth.helpers import ME, error_code
from tests.documents.test_api import image, upload_photo
from tests.students.helpers import admit

H = dict[Role, dict[str, str]]
BACKUPS = "/api/v1/system/backups"
INFO = "/api/v1/system/info"
NOW = datetime(2026, 11, 8, 3, 15, tzinfo=UTC)


@pytest.fixture(autouse=True)
def needs_pg_dump(database_url: str, settings: Settings) -> None:
    if database_url.startswith("postgresql") and shutil.which(settings.PG_DUMP) is None:
        pytest.skip("pg_dump is not installed (set PG_DUMP to its path)")


@pytest.fixture
def admin(headers: H, frozen_clock: Callable[[datetime], None]) -> dict[str, str]:
    frozen_clock(NOW)
    return headers[Role.ADMIN]


def take(client: TestClient, admin: dict[str, str]) -> dict[str, Any]:
    response = client.post(BACKUPS, headers=admin)
    assert response.status_code == 201, response.text
    result: dict[str, Any] = response.json()
    return result


def actions(db: Session) -> list[tuple[AuditAction, str]]:
    return [
        (a.action, a.summary)
        for a in db.scalars(
            select(AuditLog).where(AuditLog.entity_type == "backup").order_by(AuditLog.id)
        )
    ]


def test_an_admin_takes_a_backup_of_the_database_and_uploads(
    client: TestClient, headers: H, admin: dict[str, str], settings: Settings, db_session: Session
) -> None:
    student = admit(client, headers[Role.REGISTRAR])
    assert upload_photo(client, admin, student, image("PNG")).status_code == 200

    backup = take(client, admin)

    assert backup["status"] == "ok"
    assert backup["file_name"] == "sayeq-backup-20261108-031500.zip"
    assert backup["created_by"] == client.get(ME, headers=admin).json()["full_name"]
    assert backup["available"] is True
    path = settings.BACKUP_DIR / backup["file_name"]
    assert backup["size_bytes"] == path.stat().st_size > 0
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        manifest = json.loads(archive.read(MANIFEST))
    dialect = "postgresql" if settings.DATABASE_URL.startswith("postgresql") else "sqlite"
    assert DATABASE_MEMBER[dialect] in names
    assert [n for n in names if n.startswith("uploads/")] == [
        f"uploads/{p.relative_to(settings.UPLOAD_DIR).as_posix()}"
        for p in settings.UPLOAD_DIR.rglob("*")
        if p.is_file()
    ]
    assert manifest["database"] == dialect
    assert manifest["uploads"] == 1
    assert manifest["created_at"] == "2026-11-08T03:15:00Z"
    assert "students" in manifest["tables"]
    assert [p.name for p in settings.BACKUP_DIR.iterdir()] == [backup["file_name"]]
    assert actions(db_session) == [
        (AuditAction.BACKUP, "Backup sayeq-backup-20261108-031500.zip taken")
    ]


def test_backups_are_listed_newest_first_and_old_archives_are_pruned(
    client: TestClient,
    admin: dict[str, str],
    settings: Settings,
    frozen_clock: Callable[[datetime], None],
) -> None:
    client.app.state.settings = settings.model_copy(update={"BACKUP_KEEP": 2})  # type: ignore[attr-defined]
    for hours in range(3):
        frozen_clock(NOW + timedelta(hours=hours))
        take(client, admin)

    listed = client.get(BACKUPS, headers=admin).json()

    assert [(b["file_name"], b["available"]) for b in listed["items"]] == [
        ("sayeq-backup-20261108-051500.zip", True),
        ("sayeq-backup-20261108-041500.zip", True),
        ("sayeq-backup-20261108-031500.zip", False),
    ]
    assert sorted(p.name for p in settings.BACKUP_DIR.iterdir()) == [
        "sayeq-backup-20261108-041500.zip",
        "sayeq-backup-20261108-051500.zip",
    ]


def test_two_backups_in_one_second_get_different_names(
    client: TestClient, admin: dict[str, str]
) -> None:
    first, second = take(client, admin), take(client, admin)

    assert (first["file_name"], second["file_name"]) == (
        "sayeq-backup-20261108-031500.zip",
        "sayeq-backup-20261108-031500-2.zip",
    )


def test_a_failed_backup_is_recorded_with_its_message(
    client: TestClient, admin: dict[str, str], settings: Settings, db_session: Session
) -> None:
    blocked = settings.BACKUP_DIR
    blocked.parent.mkdir(parents=True, exist_ok=True)
    blocked.write_text("a file where the backup folder should be")

    backup = take(client, admin)
    info = client.get(INFO, headers=admin).json()

    assert backup["status"] == "failed"
    assert backup["available"] is False
    assert backup["size_bytes"] == 0
    assert backup["message"]
    assert info["last_backup"]["id"] == backup["id"]
    assert info["last_backup"]["status"] == "failed"
    assert info["last_successful_backup"] is None
    assert actions(db_session) == [(AuditAction.BACKUP, f"Backup {backup['file_name']} failed")]
    response = client.get(f"{BACKUPS}/{backup['id']}/download", headers=admin)
    assert (response.status_code, error_code(response)) == (404, "backup_file_missing")


def test_a_backup_is_refused_while_another_is_running(
    client: TestClient, admin: dict[str, str]
) -> None:
    with service._running:
        response = client.post(BACKUPS, headers=admin)

    assert (response.status_code, error_code(response)) == (409, "backup_running")


def test_downloading_a_backup_is_audited(
    client: TestClient, admin: dict[str, str], settings: Settings, db_session: Session
) -> None:
    backup = take(client, admin)

    response = client.get(f"{BACKUPS}/{backup['id']}/download", headers=admin)

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/zip"
    assert backup["file_name"] in response.headers["content-disposition"]
    assert response.content == (settings.BACKUP_DIR / backup["file_name"]).read_bytes()
    assert zipfile.ZipFile(io.BytesIO(response.content)).testzip() is None
    assert actions(db_session)[-1] == (
        AuditAction.DOWNLOAD,
        f"Downloaded {backup['file_name']}",
    )


def test_a_pruned_backup_cannot_be_downloaded(
    client: TestClient, admin: dict[str, str], settings: Settings
) -> None:
    backup = take(client, admin)
    (settings.BACKUP_DIR / backup["file_name"]).unlink()

    response = client.get(f"{BACKUPS}/{backup['id']}/download", headers=admin)

    assert (response.status_code, error_code(response)) == (404, "backup_file_missing")


def test_system_info(
    client: TestClient, headers: H, admin: dict[str, str], settings: Settings
) -> None:
    student = admit(client, headers[Role.REGISTRAR])
    upload_photo(client, admin, student, image("PNG"))
    backup = take(client, admin)

    info = client.get(INFO, headers=admin).json()

    assert info["version"]
    assert info["env"] == "test"
    assert info["database"]["kind"] in ("sqlite", "postgresql")
    assert info["database"]["size_bytes"] > 0
    assert info["database"]["revision"]
    assert info["uploads"]["files"] == 1
    assert info["uploads"]["size_bytes"] == sum(
        p.stat().st_size for p in Path(settings.UPLOAD_DIR).rglob("*") if p.is_file()
    )
    assert info["backups"] == {
        "size_bytes": backup["size_bytes"],
        "files": 1,
        "keep": settings.BACKUP_KEEP,
    }
    assert info["last_backup"]["id"] == info["last_successful_backup"]["id"] == backup["id"]


def test_system_info_before_any_backup(client: TestClient, admin: dict[str, str]) -> None:
    info = client.get(INFO, headers=admin).json()

    assert (info["last_backup"], info["last_successful_backup"]) == (None, None)
    assert info["backups"]["files"] == 0
    assert info["uploads"] == {"size_bytes": 0, "files": 0}


@pytest.mark.parametrize("role", [Role.REGISTRAR, Role.ACCOUNTANT, Role.TEACHER])
def test_only_admins_reach_the_system_endpoints(
    client: TestClient, headers: H, admin: dict[str, str], role: Role
) -> None:
    backup = take(client, admin)
    other = headers[role]

    for response in (
        client.get(INFO, headers=other),
        client.get(BACKUPS, headers=other),
        client.post(BACKUPS, headers=other),
        client.get(f"{BACKUPS}/{backup['id']}/download", headers=other),
    ):
        assert (response.status_code, error_code(response)) == (403, "forbidden")
    assert client.get(f"{BACKUPS}/{backup['id']}/download").status_code == 401


def test_unknown_backups_are_404(client: TestClient, admin: dict[str, str]) -> None:
    response = client.get(f"{BACKUPS}/9999/download", headers=admin)

    assert (response.status_code, error_code(response)) == (404, "not_found")


@pytest.mark.parametrize("url", [f"{BACKUPS}/0/download", f"{BACKUPS}?page_size=0"])
def test_bad_requests_are_422(client: TestClient, admin: dict[str, str], url: str) -> None:
    response = client.get(url, headers=admin)

    assert (response.status_code, error_code(response)) == (422, "validation_error")
