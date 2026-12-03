"""Refresh tokens (DATA_MODEL.md: refresh_tokens). Only the SHA-256 hash is stored."""

from datetime import datetime
from enum import StrEnum

from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, TimestampMixin
from app.core.types import UTCDateTime, str_enum


class RevokeReason(StrEnum):
    """Why a refresh token stopped working. Only ROTATED tokens indicate replay when reused."""

    ROTATED = "rotated"  # replaced by a newer token through /auth/refresh
    LOGOUT = "logout"
    PASSWORD_CHANGE = "password_change"
    PASSWORD_RESET = "password_reset"  # an admin set a temporary password
    REUSE_DETECTED = "reuse_detected"  # revoked because a rotated token was replayed
    USER_INACTIVE = "user_inactive"


class RefreshToken(TimestampMixin, Base):
    __tablename__ = "refresh_tokens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)
    revoked_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    revoked_reason: Mapped[RevokeReason | None] = mapped_column(str_enum(RevokeReason, length=30))
    user_agent: Mapped[str | None] = mapped_column(String(255))

    def __repr__(self) -> str:
        revoked = self.revoked_at is not None
        return f"<RefreshToken id={self.id} user_id={self.user_id} revoked={revoked}>"
