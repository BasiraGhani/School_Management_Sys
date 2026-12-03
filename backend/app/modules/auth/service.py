"""Sign-in, sessions and the signed-in user's own account (FR-AUTH-1…4, ARCHITECTURE.md §4.1).

Services never commit. Errors that must still save work (a failed sign-in counter, sessions
revoked after a reused refresh token) are raised with `keep_changes=True`.
"""

from dataclasses import dataclass
from datetime import timedelta
from functools import cache

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core import clock
from app.core.config import Settings
from app.core.errors import NotAuthenticated, ValidationFailed
from app.core.permissions import permissions_for
from app.core.security import (
    create_access_token,
    hash_password,
    hash_refresh_token,
    new_refresh_token,
    validate_password_policy,
    verify_password,
)
from app.modules.auth.models import RefreshToken, RevokeReason
from app.modules.auth.schemas import MeRead, MeUpdate, TokenRead
from app.modules.users.models import User
from app.modules.users.service import get_user_by_username

MAX_FAILED_SIGN_INS = 5
LOCKOUT = timedelta(minutes=15)
USER_AGENT_MAX = 255


@dataclass(frozen=True)
class IssuedSession:
    user: User
    access_token: str
    expires_in: int
    refresh_token: str  # plaintext, for the cookie only; never stored or logged


@cache
def _dummy_hash() -> str:
    """Verified against when the username does not exist, so both failures take as long."""
    return hash_password("dummy password for timing equalisation")


def _invalid_credentials() -> NotAuthenticated:
    return NotAuthenticated(
        "Invalid username or password.", code="invalid_credentials", keep_changes=True
    )


def _session_expired() -> NotAuthenticated:
    return NotAuthenticated("Session expired; sign in again.", keep_changes=True)


def issue_session(
    db: Session, user: User, *, settings: Settings, user_agent: str | None
) -> IssuedSession:
    """A new access token and a new stored refresh token for `user`."""
    refresh_token, token_hash = new_refresh_token()
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=clock.now_utc() + timedelta(days=settings.REFRESH_TOKEN_TTL_DAYS),
            user_agent=user_agent[:USER_AGENT_MAX] if user_agent else None,
        )
    )
    db.flush()
    access_token, expires_in = create_access_token(
        user.id,
        [role.value for role in user.roles],
        secret_key=settings.SECRET_KEY,
        ttl_minutes=settings.ACCESS_TOKEN_TTL_MINUTES,
    )
    return IssuedSession(user, access_token, expires_in, refresh_token)


def revoke_all_sessions(db: Session, user_id: int, reason: RevokeReason) -> int:
    """Revoke every open refresh token of the user; returns how many were open."""
    result = db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=clock.now_utc(), revoked_reason=reason)
        .execution_options(synchronize_session="fetch")
    )
    return int(result.rowcount)  # type: ignore[attr-defined]


def login(
    db: Session, *, username: str, password: str, settings: Settings, user_agent: str | None
) -> IssuedSession:
    """Check credentials, apply lockout, and open a session.

    Wrong username and wrong password give the same `invalid_credentials`. After
    MAX_FAILED_SIGN_INS consecutive failures the account is locked for LOCKOUT, and every
    attempt meanwhile gets `account_locked`. Success resets the counter.
    """
    user = get_user_by_username(db, username)
    if user is None:
        verify_password(password, _dummy_hash())
        raise _invalid_credentials()

    now = clock.now_utc()
    if user.locked_until is not None and user.locked_until > now:
        raise NotAuthenticated(
            "Too many failed sign-ins; the account is temporarily locked.",
            code="account_locked",
            details={"locked_until": user.locked_until.isoformat().replace("+00:00", "Z")},
        )

    if not verify_password(password, user.password_hash):
        user.failed_login_count += 1
        if user.failed_login_count >= MAX_FAILED_SIGN_INS:
            user.failed_login_count = 0
            user.locked_until = now + LOCKOUT
            db.flush()
            raise NotAuthenticated(
                "Too many failed sign-ins; the account is temporarily locked.",
                code="account_locked",
                details={"locked_until": user.locked_until.isoformat().replace("+00:00", "Z")},
                keep_changes=True,
            )
        db.flush()
        raise _invalid_credentials()

    if not user.is_active:
        raise _invalid_credentials()

    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = now
    return issue_session(db, user, settings=settings, user_agent=user_agent)


def refresh(
    db: Session, *, refresh_token: str | None, settings: Settings, user_agent: str | None
) -> IssuedSession:
    """Rotate: revoke the presented refresh token and issue a new session.

    Presenting a token that was already *rotated* means it was copied and replayed: every
    session of that user is revoked (and that is saved, although the request fails). A token
    revoked for another reason (logout, password change) is simply refused, so an old
    device does not sign the user out of the session they just started.
    """
    if not refresh_token:
        raise NotAuthenticated("No session.")
    stmt = (
        select(RefreshToken)
        .where(RefreshToken.token_hash == hash_refresh_token(refresh_token))
        .with_for_update()
    )
    stored = db.scalars(stmt).one_or_none()
    if stored is None:
        raise NotAuthenticated("No session.")

    now = clock.now_utc()
    if stored.revoked_at is not None:
        if stored.revoked_reason == RevokeReason.ROTATED:
            revoke_all_sessions(db, stored.user_id, RevokeReason.REUSE_DETECTED)
        raise _session_expired()
    if stored.expires_at <= now:
        raise _session_expired()

    user = db.get(User, stored.user_id)
    if user is None or not user.is_active:
        stored.revoked_at, stored.revoked_reason = now, RevokeReason.USER_INACTIVE
        raise _session_expired()

    stored.revoked_at, stored.revoked_reason = now, RevokeReason.ROTATED
    return issue_session(db, user, settings=settings, user_agent=user_agent)


def logout(db: Session, *, user: User, refresh_token: str | None) -> None:
    """Revoke the session's refresh token, if it belongs to the signed-in user."""
    if not refresh_token:
        return
    stored = db.scalars(
        select(RefreshToken).where(
            RefreshToken.token_hash == hash_refresh_token(refresh_token),
            RefreshToken.user_id == user.id,
            RefreshToken.revoked_at.is_(None),
        )
    ).one_or_none()
    if stored is not None:
        stored.revoked_at, stored.revoked_reason = clock.now_utc(), RevokeReason.LOGOUT
        db.flush()


def update_me(db: Session, user: User, changes: MeUpdate) -> User:
    """Update the signed-in user's own name, phone and language."""
    data = changes.model_dump(exclude_unset=True)
    if "full_name" in data and data["full_name"] is None:
        raise ValidationFailed([{"field": "full_name", "code": "required"}])
    if "phone" in data and data["phone"] == "":
        data["phone"] = None
    for field, value in data.items():
        setattr(user, field, value)
    db.flush()
    return user


def change_password(
    db: Session,
    *,
    user: User,
    current_password: str,
    new_password: str,
    settings: Settings,
    user_agent: str | None,
) -> IssuedSession:
    """Change the password, end every other session, and keep this one signed in."""
    if not verify_password(current_password, user.password_hash):
        raise ValidationFailed([{"field": "current_password", "code": "incorrect"}])
    problems = validate_password_policy(new_password, user.username)
    if problems:
        raise ValidationFailed([{"field": "new_password", "code": code} for code in problems])

    user.password_hash = hash_password(new_password)
    user.must_change_password = False
    revoke_all_sessions(db, user.id, RevokeReason.PASSWORD_CHANGE)
    return issue_session(db, user, settings=settings, user_agent=user_agent)


def me_read(user: User) -> MeRead:
    return MeRead(
        id=user.id,
        username=user.username,
        full_name=user.full_name,
        email=user.email,
        phone=user.phone,
        preferred_language=user.preferred_language,
        must_change_password=user.must_change_password,
        last_login_at=user.last_login_at,
        roles=sorted(user.roles),
        permissions=sorted(permissions_for(user)),
    )


def token_read(session: IssuedSession) -> TokenRead:
    return TokenRead(
        access_token=session.access_token,
        expires_in=session.expires_in,
        user=me_read(session.user),
    )
