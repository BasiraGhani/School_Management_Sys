"""Ending sessions. Kept apart from auth.service so other modules (users) can revoke sessions
without importing the sign-in logic, which itself imports users.service."""

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.core import clock
from app.modules.auth.models import RefreshToken, RevokeReason


def revoke_all_sessions(db: Session, user_id: int, reason: RevokeReason) -> int:
    """Revoke every open refresh token of the user; returns how many were open."""
    result = db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=clock.now_utc(), revoked_reason=reason)
        .execution_options(synchronize_session="fetch")
    )
    return int(result.rowcount)  # type: ignore[attr-defined]
