"""Backup and restore round trip on SQLite, and the `backup` / `restore` commands (P9-03).

The school is a SQLite file filled through the API (so its data is committed), with a student
photo in its upload folder; the backup is taken from the admin endpoint."""

import json
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import cli
from app.core.config import get_settings
from app.core.db import create_db_engine
from app.core.permissions import Role
from app.main import create_app
from app.modules.system import backup as archive
from app.modules.system.models import Backup, BackupStatus
from tests.auth.helpers import bearer, login
from tests.conftest import make_alembic_config, make_settings, sqlite_url
from tests.documents.test_api import image, upload_photo
from tests.factories import make_user
from tests.school import populate_school


@dataclass
class School:
    url: str
    uploads: Path
    backups: Path
    archive: Path


def counts(url: str) -> dict[str, int]:
    engine = create_db_engine(url)
    try:
        with engine.connect() as connection:
            return archive._counts(connection)
    finally:
        engine.dispose()


def files(folder: Path) -> dict[str, bytes]:
    return {
        p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()
    }


def point_cli_at(monkeypatch: pytest.MonkeyPatch, url: str, uploads: Path, backups: Path) -> None:
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setenv("UPLOAD_DIR", str(uploads))
    monkeypatch.setenv("BACKUP_DIR", str(backups))
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def fresh_settings() -> Iterator[None]:
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def school(tmp_path: Path) -> School:
    url = sqlite_url(tmp_path / "school" / "school.db")
    (tmp_path / "school").mkdir()
    command.upgrade(make_alembic_config(url), "head")
    engine = create_db_engine(url)
    with Session(engine) as db, db.begin():
        make_user(db, username="boss", roles=[Role.ADMIN])
    engine.dispose()
    uploads, backups = tmp_path / "school" / "uploads", tmp_path / "backups"
    app = create_app(make_settings(DATABASE_URL=url, UPLOAD_DIR=uploads, BACKUP_DIR=backups))
    with TestClient(app) as client:
        h = bearer(login(client, "boss").json()["access_token"])
        students = populate_school(client, h)
        assert upload_photo(client, h, students[0], image("PNG")).status_code == 200
        taken = client.post("/api/v1/system/backups", headers=h).json()
    assert taken["status"] == "ok", taken
    return School(url, uploads, backups, backups / taken["file_name"])


def test_a_backup_restores_into_an_empty_environment_with_identical_counts(
    school: School, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    expected = counts(school.url)
    # The backup's own record and its audit entry are written after the archive is made.
    expected["backups"] -= 1
    expected["audit_logs"] -= 1
    assert archive.inspect_archive(school.archive).tables == expected
    url, uploads = sqlite_url(tmp_path / "new" / "sayeq.db"), tmp_path / "new" / "uploads"
    point_cli_at(monkeypatch, url, uploads, tmp_path / "new" / "backups")

    assert cli.main(["restore", str(school.archive), "--yes"]) == 0

    assert counts(url) == expected
    assert expected["students"] == 2 and expected["payments"] == 1
    assert files(uploads) == files(school.uploads)
    app = create_app(make_settings(DATABASE_URL=url, UPLOAD_DIR=uploads))
    with TestClient(app) as client:
        h = bearer(login(client, "boss").json()["access_token"])
        students = client.get("/api/v1/students", headers=h).json()
        photo_owner = next(s for s in students["items"] if s["photo_url"])
        photo = client.get(f"/api/v1/students/{photo_owner['id']}/photo", headers=h)
    assert students["total"] == 2
    assert photo.status_code == 200


def test_a_restore_replaces_what_is_there(
    school: School, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    before = counts(school.url)
    engine = create_db_engine(school.url)
    with Session(engine) as db, db.begin():
        make_user(db, username="later")
    engine.dispose()
    (school.uploads / "stray.txt").write_text("added after the backup")
    point_cli_at(monkeypatch, school.url, school.uploads, school.backups)

    assert cli.main(["restore", str(school.archive), "--yes"]) == 0

    after = counts(school.url)
    assert after["users"] == before["users"]
    assert after["backups"] == before["backups"] - 1
    assert "stray.txt" not in files(school.uploads)
    out = capsys.readouterr().out
    assert "REPLACES everything" in out
    assert "the counts match the backup" in out


def test_a_restore_keeps_the_upload_folder_itself(
    school: School, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """In Docker the upload folder is a volume's mount point: it cannot be removed or renamed,
    only its contents replaced. A read-only parent folder makes the same restriction here."""
    parent = tmp_path / "volume-parent"
    uploads = parent / "uploads"
    (uploads / "old").mkdir(parents=True)
    (uploads / "old" / "stale.jpg").write_bytes(b"old")
    url = sqlite_url(tmp_path / "db" / "sayeq.db")
    point_cli_at(monkeypatch, url, uploads, tmp_path / "bk")
    parent.chmod(0o555)
    try:
        assert cli.main(["restore", str(school.archive), "--yes"]) == 0
    finally:
        parent.chmod(0o755)

    assert files(uploads) == files(school.uploads)
    assert not (uploads / archive.STAGING).exists()


def test_a_problem_with_the_files_leaves_the_database_untouched(
    school: School,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    uploads = tmp_path / "uploads"
    uploads.mkdir()
    uploads.chmod(0o555)  # the staging folder cannot be made
    url = sqlite_url(tmp_path / "sayeq.db")
    point_cli_at(monkeypatch, url, uploads, tmp_path / "bk")
    try:
        assert cli.main(["restore", str(school.archive), "--yes"]) == 1
    finally:
        uploads.chmod(0o755)

    assert "The restore failed" in capsys.readouterr().err
    assert not (tmp_path / "sayeq.db").exists()


def test_a_restore_needs_confirmation(
    school: School, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    url = sqlite_url(tmp_path / "new.db")
    point_cli_at(monkeypatch, url, tmp_path / "up", tmp_path / "bk")

    assert cli.main(["restore", str(school.archive)]) == 1  # no terminal, no --yes

    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda prompt: "yes")
    assert cli.main(["restore", str(school.archive)]) == 1  # the word is "restore"
    assert not (tmp_path / "new.db").exists()

    monkeypatch.setattr("builtins.input", lambda prompt: "restore")
    assert cli.main(["restore", str(school.archive)]) == 0


def test_the_backup_command_records_a_scheduled_backup(
    school: School, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    point_cli_at(monkeypatch, school.url, school.uploads, school.backups)

    assert cli.main(["backup"]) == 0

    engine = create_db_engine(school.url)
    with Session(engine) as db:
        latest = db.scalars(select(Backup).order_by(Backup.id.desc())).first()
    engine.dispose()
    assert latest is not None
    assert (latest.status, latest.created_by) == (BackupStatus.OK, None)
    assert (school.backups / latest.file_name).is_file()
    assert latest.file_name in capsys.readouterr().out


def test_a_failed_backup_command_exits_1_and_is_recorded(
    school: School, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    blocked = tmp_path / "not-a-folder"
    blocked.write_text("")
    point_cli_at(monkeypatch, school.url, school.uploads, blocked)

    assert cli.main(["backup"]) == 1

    engine = create_db_engine(school.url)
    with Session(engine) as db:
        latest = db.scalars(select(Backup).order_by(Backup.id.desc())).first()
    engine.dispose()
    assert latest is not None
    assert latest.status == BackupStatus.FAILED
    assert latest.message


def rewrite(source: Path, target: Path, **manifest_changes: object) -> Path:
    """A copy of the archive with manifest fields changed."""
    with zipfile.ZipFile(source) as old, zipfile.ZipFile(target, "w") as new:
        for item in old.infolist():
            data = old.read(item)
            if item.filename == archive.MANIFEST:
                data = json.dumps({**json.loads(data), **manifest_changes}).encode()
            new.writestr(item, data)
    return target


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"database": "postgresql"}, "no database file"),
        ({"revision": "0000deadbeef"}, "does not know"),
        ({"format": 99}, "not supported"),
    ],
)
def test_restore_refuses_an_archive_it_cannot_use(
    school: School,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    changes: dict[str, object],
    message: str,
) -> None:
    bad = rewrite(school.archive, tmp_path / "bad.zip", **changes)
    point_cli_at(monkeypatch, sqlite_url(tmp_path / "new.db"), tmp_path / "up", tmp_path / "bk")

    assert cli.main(["restore", str(bad), "--yes"]) == 1

    assert message in capsys.readouterr().err
    assert not (tmp_path / "new.db").exists()


def test_restore_refuses_a_backup_of_another_database_kind(school: School, tmp_path: Path) -> None:
    bad = tmp_path / "pg.zip"
    with zipfile.ZipFile(school.archive) as old, zipfile.ZipFile(bad, "w") as new:
        manifest = {**json.loads(old.read(archive.MANIFEST)), "database": "postgresql"}
        new.writestr(archive.MANIFEST, json.dumps(manifest))
        new.writestr(archive.DATABASE_MEMBER["postgresql"], b"dump")

    with pytest.raises(archive.BackupError, match="DATABASE_URL is sqlite"):
        archive.restore_archive(bad, make_settings(DATABASE_URL=sqlite_url(tmp_path / "x.db")))


@pytest.mark.parametrize("member", ["../evil.txt", "/etc/evil", "uploads/../../evil", "c:evil"])
def test_restore_refuses_paths_outside_its_folders(
    school: School, tmp_path: Path, member: str
) -> None:
    bad = tmp_path / "bad.zip"
    with zipfile.ZipFile(school.archive) as old, zipfile.ZipFile(bad, "w") as new:
        for item in old.infolist():
            new.writestr(item, old.read(item))
        new.writestr(member, b"x")

    with pytest.raises(archive.BackupError, match="unsafe path"):
        archive.inspect_archive(bad)


def test_restore_refuses_a_file_that_is_not_a_backup(tmp_path: Path) -> None:
    not_zip = tmp_path / "notes.zip"
    not_zip.write_text("hello")
    no_manifest = tmp_path / "plain.zip"
    with zipfile.ZipFile(no_manifest, "w") as z:
        z.writestr("a.txt", "a")

    with pytest.raises(archive.BackupError, match="Cannot read"):
        archive.inspect_archive(not_zip)
    with pytest.raises(archive.BackupError, match="no manifest"):
        archive.inspect_archive(no_manifest)


def test_archive_names_and_retention(tmp_path: Path) -> None:
    now = datetime(2026, 12, 8, 3, 15, 9, tzinfo=UTC)
    first = archive.archive_name(now, set())
    second = archive.archive_name(now, {first})
    third = archive.archive_name(now, {first, second})
    older = archive.archive_name(datetime(2026, 12, 7, 23, 0, tzinfo=UTC), set())
    for name in (first, second, third, older, "notes.zip"):
        (tmp_path / name).write_text(name)

    assert (first, second, third) == (
        "sayeq-backup-20261208-031509.zip",
        "sayeq-backup-20261208-031509-2.zip",
        "sayeq-backup-20261208-031509-3.zip",
    )
    assert [p.name for p in archive.archives(tmp_path)] == [third, second, first, older]
    assert archive.prune(tmp_path, 2) == [first, older]
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted([second, third, "notes.zip"])


@pytest.mark.parametrize("name", ["../sayeq.db", "notes.zip", "sayeq-backup-x.zip", ""])
def test_only_archive_names_are_looked_up(tmp_path: Path, name: str) -> None:
    (tmp_path / "notes.zip").write_text("x")

    assert archive.archive_path(tmp_path, name) is None
