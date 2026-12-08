"""Backups taken by the admin page or the `backup` command (DATA_MODEL.md: backups)."""

import datetime
from enum import StrEnum

from sqlalchemy import BigInteger, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core import clock
from app.core.db import Base
from app.core.types import UTCDateTime, str_enum
from app.modules.users.models import User


class BackupStatus(StrEnum):
    OK = "ok"
    FAILED = "failed"


class Backup(Base):
    __tablename__ = "backups"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    created_at: Mapped[datetime.datetime] = mapped_column(
        UTCDateTime, default=clock.now_utc, index=True
    )
    file_name: Mapped[str] = mapped_column(String(255))
    # BigInteger: an archive with many uploads can pass 2 GB.
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    # Null: taken by the `backup` command (a scheduled backup).
    created_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    status: Mapped[BackupStatus] = mapped_column(str_enum(BackupStatus))
    message: Mapped[str | None] = mapped_column(String(500))

    creator: Mapped[User | None] = relationship()
