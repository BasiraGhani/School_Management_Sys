"""Sign-in, sessions and the signed-in user's own account (FR-AUTH-1…4, ARCHITECTURE.md §4.1).

Services never commit. Errors that must still save work (a failed sign-in counter, sessions
revoked after a reused refresh token) are raised with `keep_changes=True`.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import cache

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import audit, clock
from app.core.audit import AuditAction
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
from app.modules.auth.sessions import revoke_all_sessions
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


def _locked(until: datetime, *, keep_changes: bool) -> NotAuthenticated:
    return NotAuthenticated(
        "Too many failed sign-ins; the account is temporarily locked.",
        code="account_locked",
        details={"locked_until": until.isoformat().replace("+00:00", "Z")},
        keep_changes=keep_changes,
    )


def _failed(db: Session, user: User | None, summary: str) -> None:
    """Record a failed sign-in. Saved although the request fails (keep_changes)."""
    audit.record(db, user, AuditAction.LOGIN_FAILED, "user", user.id if user else None, summary)


def login(
    db: Session, *, username: str, password: str, settings: Settings, user_agent: str | None
) -> IssuedSession:
    """Check credentials, apply lockout, and open a session.

    Wrong username and wrong password give the same `invalid_credentials`. After
    MAX_FAILED_SIGN_INS consecutive failures the account is locked for LOCKOUT, and every
    attempt meanwhile gets `account_locked`. Success resets the counter. Every attempt is
    audited (`login` or `login_failed`); the password never is.
    """
    user = get_user_by_username(db, username)
    if user is None:
        verify_password(password, _dummy_hash())
        _failed(db, None, f"Failed sign-in for unknown username '{username.strip()[:50]}'")
        raise _invalid_credentials()

    now = clock.now_utc()
    if user.locked_until is not None and user.locked_until > now:
        _failed(db, user, "Sign-in refused: account is locked")
        raise _locked(user.locked_until, keep_changes=True)

    if not verify_password(password, user.password_hash):
        user.failed_login_count += 1
        if user.failed_login_count >= MAX_FAILED_SIGN_INS:
            user.failed_login_count = 0
            user.locked_until = now + LOCKOUT
            _failed(db, user, f"Wrong password; account locked for {LOCKOUT.seconds // 60} minutes")
            raise _locked(user.locked_until, keep_changes=True)
        _failed(db, user, f"Wrong password ({user.failed_login_count} of {MAX_FAILED_SIGN_INS})")
        raise _invalid_credentials()

    if not user.is_active:
        _failed(db, user, "Sign-in refused: account is deactivated")
        raise _invalid_credentials()

    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = now
    session = issue_session(db, user, settings=settings, user_agent=user_agent)
    audit.record(db, user, AuditAction.LOGIN, "user", user.id, "Signed in")
    return session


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
    audit.record(db, user, AuditAction.LOGOUT, "user", user.id, "Signed out")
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
    fields = ("full_name", "phone", "preferred_language")
    before = audit.snapshot(user, fields)
    data = changes.model_dump(exclude_unset=True)
    if "full_name" in data and data["full_name"] is None:
        raise ValidationFailed([{"field": "full_name", "code": "required"}])
    if "phone" in data and data["phone"] == "":
        data["phone"] = None
    for field, value in data.items():
        setattr(user, field, value)
    db.flush()
    changed = audit.diff(before, audit.snapshot(user, fields))
    if changed:
        audit.record(db, user, AuditAction.UPDATE, "user", user.id, "Updated own profile", changed)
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

    was_forced = user.must_change_password
    user.password_hash = hash_password(new_password)
    user.must_change_password = False
    revoke_all_sessions(db, user.id, RevokeReason.PASSWORD_CHANGE)
    session = issue_session(db, user, settings=settings, user_agent=user_agent)
    audit.record(
        db,
        user,
        AuditAction.PASSWORD_CHANGE,
        "user",
        user.id,
        "Changed own password",
        audit.diff({"must_change_password": was_forced}, {"must_change_password": False}),
    )
    return session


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
