"""Backup archives: the database and the uploaded files in one ZIP (FR-SYS-1, NFR-REL-1).

An archive `sayeq-backup-YYYYMMDD-HHMMSS.zip` (UTC) holds:

- `manifest.json`: the archive format, the app version, the database kind, the migration
  revision and the number of rows in every table, all taken from the same moment as the dump;
- the database: `database.sqlite3` (a copy made with SQLite's online backup API, safe while the
  app is running) or `database.pgdump` (`pg_dump --format=custom` of the app's schema, taken
  from the same snapshot as the row counts);
- `uploads/…`: every file under `UPLOAD_DIR`.

A restore goes into the same kind of database (SQLite into SQLite, PostgreSQL into PostgreSQL;
to change database kind, restore and then use `scripts/sqlite_to_postgres.py`). It replaces the
database's contents and the upload folder, and checks the row counts against the manifest.

Uses no raw SQL: PostgreSQL's snapshot and size functions are called through `select(func…)`.
"""

import json
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
import zipfile
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path, PurePosixPath

from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from alembic.util.exc import CommandError
from sqlalchemy import Connection, Engine, func, select
from sqlalchemy.engine import URL

import app.models  # noqa: F401  (registers every table on Base.metadata)
from app.core.config import Settings
from app.core.db import Base, create_db_engine

FORMAT = 1
MANIFEST = "manifest.json"
DATABASE_MEMBER = {"sqlite": "database.sqlite3", "postgresql": "database.pgdump"}
UPLOADS = "uploads"
ARCHIVE_NAME = re.compile(r"^sayeq-backup-(\d{8}-\d{6})(?:-(\d+))?\.zip$")
MIGRATIONS_DIR = Path(__file__).resolve().parents[3] / "alembic"
PG_TIMEOUT_SECONDS = 3600


class BackupError(Exception):
    """A backup or restore could not be made. The message is safe to show and store: it never
    contains the database password."""


@dataclass
class Manifest:
    format: int
    app_version: str
    created_at: str
    database: str
    revision: str
    tables: dict[str, int]
    uploads: int

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2, sort_keys=True) + "\n"


@dataclass
class RestoreReport:
    manifest: Manifest
    counts: dict[str, int] = field(default_factory=dict)

    @property
    def mismatches(self) -> list[str]:
        return [
            f"{table}: {expected} in the backup, {self.counts.get(table)} restored"
            for table, expected in sorted(self.manifest.tables.items())
            if self.counts.get(table) != expected
        ]


# --- names and retention -------------------------------------------------------------------


def archive_name(now: datetime, existing: set[str]) -> str:
    """`sayeq-backup-YYYYMMDD-HHMMSS.zip` for `now` (UTC), with `-2`, `-3`… when taken twice in
    the same second."""
    base = f"sayeq-backup-{now:%Y%m%d-%H%M%S}"
    name, n = f"{base}.zip", 1
    while name in existing:
        n += 1
        name = f"{base}-{n}.zip"
    return name


def _order(name: str) -> tuple[str, int]:
    match = ARCHIVE_NAME.match(name)
    assert match is not None
    return match.group(1), int(match.group(2) or 1)


def archives(directory: Path) -> list[Path]:
    """The backup archives in `directory`, newest first. Other files are ignored."""
    if not directory.is_dir():
        return []
    found = [p for p in directory.iterdir() if p.is_file() and ARCHIVE_NAME.match(p.name)]
    return sorted(found, key=lambda p: _order(p.name), reverse=True)


def prune(directory: Path, keep: int) -> list[str]:
    """Delete all but the newest `keep` archives; returns the names deleted."""
    removed = []
    for old in archives(directory)[keep:]:
        old.unlink(missing_ok=True)
        removed.append(old.name)
    return removed


def archive_path(directory: Path, file_name: str) -> Path | None:
    """The archive `file_name` in `directory`, or None if the name is not an archive name or
    the file is gone. Only names matching the pattern are looked up, so no path can escape."""
    if not ARCHIVE_NAME.match(file_name):
        return None
    path = directory / file_name
    return path if path.is_file() else None


# --- helpers ---------------------------------------------------------------------------------


def _revision(connection: Connection) -> str:
    revision = MigrationContext.configure(connection).get_current_revision()
    if revision is None:
        raise BackupError("The database has no schema; run `alembic upgrade head` first.")
    return revision


def _counts(connection: Connection) -> dict[str, int]:
    return {
        table.name: int(connection.scalar(select(func.count()).select_from(table)) or 0)
        for table in Base.metadata.sorted_tables
    }


def _upload_files(directory: Path) -> Iterator[tuple[Path, str]]:
    """(path, archive name) for every file under `directory`, in a stable order; a staging
    folder left by an interrupted restore is skipped."""
    if not directory.is_dir():
        return
    for path in sorted(directory.rglob("*")):
        if path.relative_to(directory).parts[0] == STAGING:
            continue
        if path.is_file() and not path.is_symlink():
            yield path, f"{UPLOADS}/{path.relative_to(directory).as_posix()}"


def _safe_member(name: str) -> bool:
    """A member that extracts inside its folder: relative, no `..`, no drive or backslash."""
    path = PurePosixPath(name)
    return (
        bool(name)
        and not path.is_absolute()
        and ".." not in path.parts
        and "\\" not in name
        and ":" not in name
    )


def _sqlite_file(url: URL) -> Path:
    if not url.database or url.database == ":memory:":
        raise BackupError("Only a SQLite database stored in a file can be backed up or restored.")
    return Path(url.database)


# --- PostgreSQL client programs --------------------------------------------------------------


def _pg_env(url: URL) -> dict[str, str]:
    """libpq environment for `url`, so the password never appears on a command line."""
    env = dict(os.environ)
    values = {
        "PGHOST": url.host,
        "PGPORT": str(url.port) if url.port else None,
        "PGUSER": url.username,
        "PGPASSWORD": url.password,
        "PGDATABASE": url.database,
    }
    query = {k: v if isinstance(v, str) else v[0] for k, v in url.query.items()}
    values["PGOPTIONS"] = query.get("options")
    values["PGSSLMODE"] = query.get("sslmode")
    values["PGHOST"] = values["PGHOST"] or query.get("host")
    env.update({k: v for k, v in values.items() if v})
    return env


def _pg_schema(url: URL) -> str:
    """The schema the app's tables are in: the first of `search_path` in the URL's `options`
    (as the tests use), else `public`."""
    options = url.query.get("options")
    text = options if isinstance(options, str) else (options[0] if options else "")
    match = re.search(r"search_path=([A-Za-z_][A-Za-z0-9_]*)", text)
    return match.group(1) if match else "public"


def _run(command: list[str], env: Mapping[str, str], what: str) -> None:
    try:
        result = subprocess.run(
            command, env=dict(env), capture_output=True, text=True, timeout=PG_TIMEOUT_SECONDS
        )
    except FileNotFoundError:
        raise BackupError(
            f"{command[0]} was not found. Install the PostgreSQL client programs or set "
            f"{what} to the program's full path."
        ) from None
    except subprocess.TimeoutExpired:
        raise BackupError(f"{command[0]} did not finish in {PG_TIMEOUT_SECONDS} seconds.") from None
    if result.returncode != 0:
        lines = [line for line in result.stderr.strip().splitlines() if line.strip()]
        detail = lines[-1] if lines else f"exit status {result.returncode}"
        raise BackupError(f"{Path(command[0]).name} failed: {detail}"[:480])


# --- backup ----------------------------------------------------------------------------------


@contextmanager
def _dump(
    engine: Engine, settings: Settings, folder: Path
) -> Iterator[tuple[Path, str, dict[str, int]]]:
    """Dump the database into `folder`; yields (file, revision, row counts) of one moment."""
    if engine.dialect.name == "sqlite":
        target = folder / DATABASE_MEMBER["sqlite"]
        with engine.connect() as connection:
            source = connection.connection.driver_connection
            assert isinstance(source, sqlite3.Connection)
            copy = sqlite3.connect(target)
            try:
                source.backup(copy)
            finally:
                copy.close()
        snapshot = create_db_engine(f"sqlite:///{target}")
        try:
            with snapshot.connect() as connection:
                yield target, _revision(connection), _counts(connection)
        finally:
            snapshot.dispose()
        return

    if engine.dialect.name != "postgresql":
        raise BackupError(f"Backups are not supported on {engine.dialect.name}.")
    target = folder / DATABASE_MEMBER["postgresql"]
    connection = engine.connect().execution_options(isolation_level="REPEATABLE READ")
    with connection, connection.begin():
        snapshot_id = connection.scalar(select(func.pg_export_snapshot()))
        revision = _revision(connection)
        counts = _counts(connection)
        _run(
            [
                settings.PG_DUMP,
                "--format=custom",
                "--no-owner",
                "--no-privileges",
                f"--schema={_pg_schema(engine.url)}",
                f"--snapshot={snapshot_id}",
                f"--file={target}",
            ],
            _pg_env(engine.url),
            "PG_DUMP",
        )
    yield target, revision, counts


def create_archive(
    engine: Engine, settings: Settings, file_name: str, *, app_version: str, now: datetime
) -> Path:
    """Write the archive `file_name` into `BACKUP_DIR`. A failed backup leaves no file."""
    directory = settings.BACKUP_DIR
    directory.mkdir(parents=True, exist_ok=True)
    final = directory / file_name
    partial = directory / f".{file_name}.partial"
    try:
        with (
            tempfile.TemporaryDirectory(dir=directory, prefix=".dump-") as folder,
            _dump(engine, settings, Path(folder)) as (database, revision, counts),
            zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as archive,
        ):
            archive.write(database, DATABASE_MEMBER[engine.dialect.name])
            uploads = 0
            for path, name in _upload_files(settings.UPLOAD_DIR):
                archive.write(path, name)
                uploads += 1
            manifest = Manifest(
                format=FORMAT,
                app_version=app_version,
                created_at=now.isoformat().replace("+00:00", "Z"),
                database=engine.dialect.name,
                revision=revision,
                tables=counts,
                uploads=uploads,
            )
            archive.writestr(MANIFEST, manifest.to_json())
        partial.replace(final)
    except BaseException:
        partial.unlink(missing_ok=True)
        raise
    return final


# --- restore ---------------------------------------------------------------------------------


def read_manifest(archive: zipfile.ZipFile) -> Manifest:
    """The archive's manifest, after checking it is a backup this version can restore."""
    names = archive.namelist()
    unsafe = [n for n in names if not _safe_member(n)]
    if unsafe:
        raise BackupError(f"The archive contains an unsafe path: {unsafe[0]!r}.")
    if MANIFEST not in names:
        raise BackupError("This file is not a backup made by this application (no manifest).")
    try:
        data = json.loads(archive.read(MANIFEST))
        manifest = Manifest(**data)
    except (ValueError, TypeError) as exc:
        raise BackupError(f"The backup's manifest cannot be read: {exc}") from None
    if manifest.format != FORMAT:
        raise BackupError(f"Backup format {manifest.format} is not supported (expected {FORMAT}).")
    if DATABASE_MEMBER.get(manifest.database) not in names:
        raise BackupError("The archive has no database file.")
    return manifest


def inspect_archive(path: Path) -> Manifest:
    try:
        with zipfile.ZipFile(path) as archive:
            return read_manifest(archive)
    except (zipfile.BadZipFile, OSError) as exc:
        raise BackupError(f"Cannot read {path.name}: {exc}") from None


def _check_revision(revision: str) -> None:
    try:
        known = ScriptDirectory(str(MIGRATIONS_DIR)).get_revision(revision)
    except CommandError:
        known = None
    if known is None:
        raise BackupError(
            f"The backup is at migration {revision}, which this version of the application does "
            "not know. Restore it with the version that made it, or a newer one."
        )


def restore_archive(path: Path, settings: Settings) -> RestoreReport:
    """Replace the database and the upload folder's contents with the archive's.

    The application must be stopped. The database must be of the kind the backup was taken
    from. Afterwards, run `alembic upgrade head` if the application is newer than the backup.

    The uploaded files are extracted first, into a staging folder inside the upload folder (the
    same disk, and in Docker the same volume), so a problem with them stops the restore before
    the database is touched. The upload folder itself is kept, because in Docker it is a mount
    point that cannot be removed or renamed; only what is in it is replaced.
    """
    try:
        archive = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as exc:
        raise BackupError(f"Cannot read {path.name}: {exc}") from None
    engine = create_db_engine(settings.DATABASE_URL)
    staging: Path | None = None
    try:
        with archive:
            manifest = read_manifest(archive)
            if manifest.database != engine.dialect.name:
                raise BackupError(
                    f"The backup is of a {manifest.database} database but DATABASE_URL is "
                    f"{engine.dialect.name}. Restore into {manifest.database}; to move to "
                    "PostgreSQL afterwards, use scripts/sqlite_to_postgres.py."
                )
            _check_revision(manifest.revision)
            staging = _stage_uploads(archive, settings.UPLOAD_DIR)
            with tempfile.TemporaryDirectory(prefix="sayeq-restore-") as folder:
                database = Path(archive.extract(DATABASE_MEMBER[manifest.database], folder))
                engine.dispose()
                if manifest.database == "sqlite":
                    _restore_sqlite(database, _sqlite_file(engine.url))
                else:
                    _run(
                        [
                            settings.PG_RESTORE,
                            "--clean",
                            "--if-exists",
                            "--no-owner",
                            "--no-privileges",
                            "--single-transaction",
                            "--exit-on-error",
                            f"--dbname={engine.url.database}",
                            str(database),
                        ],
                        _pg_env(engine.url),
                        "PG_RESTORE",
                    )
            with engine.connect() as connection:
                report = RestoreReport(manifest=manifest, counts=_counts(connection))
            _swap_uploads(staging, settings.UPLOAD_DIR)
            staging = None
    except (zipfile.BadZipFile, OSError) as exc:
        raise BackupError(f"The restore failed: {exc}") from None
    finally:
        engine.dispose()
        if staging is not None:
            shutil.rmtree(staging, ignore_errors=True)
    return report


def _restore_sqlite(source_file: Path, target_file: Path) -> None:
    target_file.parent.mkdir(parents=True, exist_ok=True)
    source = sqlite3.connect(source_file)
    target = sqlite3.connect(target_file)
    try:
        source.backup(target)  # replaces every page of the target
    finally:
        target.close()
        source.close()


STAGING = ".restoring"


def _stage_uploads(archive: zipfile.ZipFile, upload_dir: Path) -> Path:
    """Extract the archive's uploads into `upload_dir/.restoring`."""
    staging = upload_dir / STAGING
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    prefix = f"{UPLOADS}/"
    for info in archive.infolist():
        if info.filename.startswith(prefix) and not info.is_dir():
            destination = staging / info.filename[len(prefix) :]
            destination.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as source, destination.open("wb") as out:
                shutil.copyfileobj(source, out)
    return staging


def _swap_uploads(staging: Path, upload_dir: Path) -> None:
    """Delete what is in `upload_dir` (except the staging folder), then move the staged files
    in. Moves within one disk are renames, so this is quick and needs no extra space."""
    for entry in upload_dir.iterdir():
        if entry == staging:
            continue
        if entry.is_dir() and not entry.is_symlink():
            shutil.rmtree(entry)
        else:
            entry.unlink()
    for entry in staging.iterdir():
        entry.rename(upload_dir / entry.name)
    staging.rmdir()


def database_size(engine: Engine) -> int:
    """Bytes the database takes on disk (SQLite: the file and its write-ahead log)."""
    if engine.dialect.name == "sqlite":
        file = _sqlite_file(engine.url)
        return sum(p.stat().st_size for p in (file, Path(f"{file}-wal")) if p.exists())
    with engine.connect() as connection:
        return int(connection.scalar(select(func.pg_database_size(func.current_database()))) or 0)


def folder_size(directory: Path) -> tuple[int, int]:
    """(bytes, files) under `directory`."""
    total = files = 0
    for path, _ in _upload_files(directory):
        total += path.stat().st_size
        files += 1
    return total, files
