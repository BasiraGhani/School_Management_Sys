from datetime import datetime

from pydantic import BaseModel

from app.modules.system.models import BackupStatus


class HealthRead(BaseModel):
    status: str
    version: str
    env: str


class BackupRead(BaseModel):
    """One backup attempt. `available` is whether its archive is still on the server (older
    ones are removed by retention; a failed one has none)."""

    id: int
    created_at: datetime
    file_name: str
    size_bytes: int
    status: BackupStatus
    message: str | None
    created_by: str | None  # null: taken by the scheduled `backup` command
    available: bool


class DatabaseInfo(BaseModel):
    kind: str  # sqlite | postgresql
    size_bytes: int
    revision: str | None


class StorageInfo(BaseModel):
    size_bytes: int
    files: int


class BackupStorageInfo(StorageInfo):
    keep: int  # the newest this many archives are kept


class SystemInfo(BaseModel):
    version: str
    env: str
    database: DatabaseInfo
    uploads: StorageInfo
    backups: BackupStorageInfo
    last_backup: BackupRead | None
    last_successful_backup: BackupRead | None
