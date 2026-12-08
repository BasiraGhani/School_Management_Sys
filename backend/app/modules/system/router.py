"""/health (public) and /system: information and backups (FR-SYS-1, FR-SYS-2), `system:manage`."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, status
from fastapi.responses import FileResponse
from sqlalchemy import Engine

from app.core.config import Settings
from app.core.db import DbSession
from app.core.deps import get_app_settings, get_engine
from app.core.pagination import Page, Pagination
from app.core.permissions import Permission, require
from app.modules.system import service
from app.modules.system.schemas import BackupRead, HealthRead, SystemInfo
from app.modules.users.models import User

router = APIRouter(tags=["system"])

AppSettings = Annotated[Settings, Depends(get_app_settings)]
AppEngine = Annotated[Engine, Depends(get_engine)]
Admin = Annotated[User, Depends(require(Permission.SYSTEM_MANAGE))]
BackupId = Annotated[int, Path(ge=1)]


@router.get("/health", response_model=HealthRead)
def health(settings: AppSettings) -> HealthRead:
    """Liveness check. Public: listed in the auth allowlist (ARCHITECTURE.md §4.4)."""
    return service.get_health(settings)


@router.get("/system/info", response_model=SystemInfo)
def system_info(_: Admin, db: DbSession, engine: AppEngine, settings: AppSettings) -> SystemInfo:
    """Version, database kind and size, storage used, and the last backups."""
    return service.system_info(db, engine, settings)


@router.get("/system/backups", response_model=Page[BackupRead])
def list_backups(
    _: Admin, db: DbSession, settings: AppSettings, params: Pagination
) -> Page[BackupRead]:
    """Every backup attempt, newest first."""
    return service.list_backups(db, settings, params)


@router.post("/system/backups", response_model=BackupRead, status_code=status.HTTP_201_CREATED)
def take_backup(user: Admin, db: DbSession, engine: AppEngine, settings: AppSettings) -> BackupRead:
    """Take a backup now (database and uploaded files). The attempt is recorded either way: a
    failure comes back with `status: failed` and its `message`. 409 `backup_running` while
    another backup is being taken."""
    row = service.take_backup(db, engine, settings, user)
    return service.backup_read(row, settings)


@router.get(
    "/system/backups/{backup_id}/download",
    response_class=FileResponse,
    responses={200: {"content": {"application/zip": {}}}},
)
def download_backup(
    backup_id: BackupId, user: Admin, db: DbSession, settings: AppSettings
) -> FileResponse:
    """The backup archive (ZIP). Audited. 404 `backup_file_missing` once retention removed it."""
    path = service.download(db, settings, backup_id, user)
    return FileResponse(
        path,
        media_type="application/zip",
        filename=path.name,
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )
