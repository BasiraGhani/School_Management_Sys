"""System information and backups (FR-SYS-1, FR-SYS-2). Services never commit."""

import logging
import threading
from importlib.metadata import version
from pathlib import Path

from alembic.runtime.migration import MigrationContext
from sqlalchemy import ColumnElement, Engine, Select, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from app.core import audit, clock
from app.core.audit import AuditAction
from app.core.config import Settings
from app.core.errors import Conflict, NotFound
from app.core.pagination import Page, PageParams, paginate
from app.modules.system import backup as archive
from app.modules.system.models import Backup, BackupStatus
from app.modules.system.schemas import (
    BackupRead,
    BackupStorageInfo,
    DatabaseInfo,
    HealthRead,
    StorageInfo,
    SystemInfo,
)
from app.modules.users.models import User

PACKAGE_NAME = "sayeq-backend"

logger = logging.getLogger("app.backup")

# One backup at a time in this process (the admin page and the scheduled command may overlap;
# the command runs in its own process, and its archive gets its own name).
_running = threading.Lock()


def app_version() -> str:
    """The backend version, read from the installed package metadata (pyproject.toml)."""
    return version(PACKAGE_NAME)


def get_health(settings: Settings) -> HealthRead:
    return HealthRead(status="ok", version=app_version(), env=settings.ENV)


def backup_read(row: Backup, settings: Settings) -> BackupRead:
    return BackupRead(
        id=row.id,
        created_at=row.created_at,
        file_name=row.file_name,
        size_bytes=row.size_bytes,
        status=row.status,
        message=row.message,
        created_by=row.creator.full_name if row.creator else None,
        available=row.status == BackupStatus.OK
        and archive.archive_path(settings.BACKUP_DIR, row.file_name) is not None,
    )


def take_backup(db: Session, engine: Engine, settings: Settings, actor: User | None) -> Backup:
    """Write a backup archive and record the attempt, successful or not, with an audit entry.

    A failure is not raised: it is recorded with status `failed` and its message, so the system
    page shows it. Afterwards only the newest `BACKUP_KEEP` archives are kept."""
    if not _running.acquire(blocking=False):
        raise Conflict("A backup is already being taken.", code="backup_running")
    try:
        now = clock.now_utc()
        existing = {p.name for p in archive.archives(settings.BACKUP_DIR)}
        name = archive.archive_name(now, existing)
        try:
            path = archive.create_archive(
                engine, settings, name, app_version=app_version(), now=now
            )
        except (archive.BackupError, OSError, SQLAlchemyError) as exc:
            logger.warning("backup_failed", extra={"file_name": name, "error": type(exc).__name__})
            message = str(exc) if isinstance(exc, archive.BackupError) else _describe(exc)
            row = Backup(
                created_at=now,
                file_name=name,
                size_bytes=0,
                created_by=actor.id if actor else None,
                status=BackupStatus.FAILED,
                message=message[:500],
            )
        else:
            row = Backup(
                created_at=now,
                file_name=name,
                size_bytes=path.stat().st_size,
                created_by=actor.id if actor else None,
                status=BackupStatus.OK,
            )
            archive.prune(settings.BACKUP_DIR, settings.BACKUP_KEEP)
        db.add(row)
        db.flush()
        audit.record(
            db,
            actor,
            AuditAction.BACKUP,
            "backup",
            row.id,
            f"Backup {name} {'taken' if row.status == BackupStatus.OK else 'failed'}",
            {"status": [None, row.status.value], "size_bytes": [None, row.size_bytes]},
        )
        return row
    finally:
        _running.release()


def _describe(exc: Exception) -> str:
    """A storable message for an unexpected error. Database errors are reduced to their class:
    their text may hold connection details."""
    if isinstance(exc, SQLAlchemyError):
        return f"Database error ({type(exc).__name__}) while taking the backup."
    return f"{type(exc).__name__}: {exc}"


def _query() -> Select[Backup]:
    return select(Backup).options(selectinload(Backup.creator))


def list_backups(db: Session, settings: Settings, params: PageParams) -> Page[BackupRead]:
    """Newest first."""
    stmt = _query().order_by(Backup.created_at.desc(), Backup.id.desc())
    return paginate(db, stmt, params).map(lambda row: backup_read(row, settings))


def download(db: Session, settings: Settings, backup_id: int, actor: User) -> Path:
    """The archive's path, after recording who downloaded it."""
    row = db.scalars(_query().where(Backup.id == backup_id)).one_or_none()
    if row is None:
        raise NotFound("Backup not found.")
    path = (
        archive.archive_path(settings.BACKUP_DIR, row.file_name)
        if row.status == BackupStatus.OK
        else None
    )
    if path is None:
        raise NotFound("This backup's file is no longer on the server.", code="backup_file_missing")
    audit.record(db, actor, AuditAction.DOWNLOAD, "backup", row.id, f"Downloaded {row.file_name}")
    return path


def _latest(db: Session, *conditions: ColumnElement[bool]) -> Backup | None:
    stmt = _query().where(*conditions).order_by(Backup.created_at.desc(), Backup.id.desc())
    return db.scalars(stmt.limit(1)).first()


def system_info(db: Session, engine: Engine, settings: Settings) -> SystemInfo:
    revision = MigrationContext.configure(db.connection()).get_current_revision()
    uploads_size, uploads_files = archive.folder_size(settings.UPLOAD_DIR)
    kept = archive.archives(settings.BACKUP_DIR)
    last = _latest(db)
    last_ok = _latest(db, Backup.status == BackupStatus.OK)
    return SystemInfo(
        version=app_version(),
        env=settings.ENV,
        database=DatabaseInfo(
            kind=engine.dialect.name, size_bytes=archive.database_size(engine), revision=revision
        ),
        uploads=StorageInfo(size_bytes=uploads_size, files=uploads_files),
        backups=BackupStorageInfo(
            size_bytes=sum(p.stat().st_size for p in kept),
            files=len(kept),
            keep=settings.BACKUP_KEEP,
        ),
        last_backup=backup_read(last, settings) if last else None,
        last_successful_backup=backup_read(last_ok, settings) if last_ok else None,
    )
