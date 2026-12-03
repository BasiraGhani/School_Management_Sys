"""Passwords and tokens (NFR-SEC-1, ARCHITECTURE.md §4.1).

- Passwords: Argon2id through pwdlib. Plaintext passwords are never stored, logged or put
  in error messages; only the policy *codes* below are reported.
- Access tokens: JWT HS256 with claims sub, roles, iat, exp. Expiry is checked against
  `clock.now_utc()`, not the system clock, so tests can move time.
- Refresh tokens: 256 random bits; only their SHA-256 hash is stored.
"""

import hashlib
import secrets
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher

from app.core import clock

PASSWORD_MIN_LENGTH = 8

# Codes reported by validate_password_policy (used as field-error codes by the API).
PASSWORD_TOO_SHORT = "password_too_short"
PASSWORD_SAME_AS_USERNAME = "password_same_as_username"

_hasher = PasswordHash((Argon2Hasher(),))  # argon2id by default


def hash_password(password: str) -> str:
    """An Argon2id hash with a random salt: equal passwords give different hashes."""
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """True when `password` matches `password_hash`. A malformed hash counts as no match."""
    try:
        return _hasher.verify(password, password_hash)
    except Exception:  # pwdlib raises for unknown or corrupt hash formats
        return False


def validate_password_policy(password: str, username: str) -> list[str]:
    """Policy violations as codes; empty when the password is acceptable.

    Rules: at least PASSWORD_MIN_LENGTH characters, and not equal to the username
    (compared without regard to case or surrounding spaces).
    """
    problems: list[str] = []
    if len(password) < PASSWORD_MIN_LENGTH:
        problems.append(PASSWORD_TOO_SHORT)
    if password.strip().casefold() == username.strip().casefold():
        problems.append(PASSWORD_SAME_AS_USERNAME)
    return problems


# --- access tokens (JWT) --------------------------------------------------------------------

JWT_ALGORITHM = "HS256"


class InvalidToken(Exception):
    """The access token is missing, malformed, tampered with or expired."""


@dataclass(frozen=True)
class AccessTokenClaims:
    user_id: int
    roles: tuple[str, ...]
    issued_at: datetime
    expires_at: datetime


def create_access_token(
    user_id: int, roles: Iterable[str], *, secret_key: str, ttl_minutes: int
) -> tuple[str, int]:
    """A signed access token and its lifetime in seconds."""
    now = clock.now_utc()
    ttl = timedelta(minutes=ttl_minutes)
    payload = {
        "sub": str(user_id),
        "roles": sorted(roles),
        "iat": int(now.timestamp()),
        "exp": int((now + ttl).timestamp()),
    }
    return jwt.encode(payload, secret_key, algorithm=JWT_ALGORITHM), int(ttl.total_seconds())


def decode_access_token(token: str, *, secret_key: str) -> AccessTokenClaims:
    """Verify signature, algorithm and required claims, then expiry against the app clock."""
    try:
        payload = jwt.decode(
            token,
            secret_key,
            algorithms=[JWT_ALGORITHM],
            options={"require": ["sub", "iat", "exp"], "verify_exp": False, "verify_iat": False},
        )
        user_id = int(payload["sub"])
        issued_at = datetime.fromtimestamp(int(payload["iat"]), UTC)
        expires_at = datetime.fromtimestamp(int(payload["exp"]), UTC)
        roles = payload.get("roles", [])
        if not isinstance(roles, list) or not all(isinstance(r, str) for r in roles):
            raise InvalidToken("bad roles claim")
    except (jwt.PyJWTError, ValueError, TypeError, KeyError) as exc:
        raise InvalidToken(str(exc)) from exc
    if expires_at <= clock.now_utc():
        raise InvalidToken("expired")
    return AccessTokenClaims(user_id, tuple(roles), issued_at, expires_at)


# --- refresh tokens ---------------------------------------------------------------------------


def new_refresh_token() -> tuple[str, str]:
    """A new refresh token (sent to the browser) and its hash (stored)."""
    token = secrets.token_urlsafe(32)  # 256 bits
    return token, hash_refresh_token(token)


def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


# --- temporary passwords --------------------------------------------------------------------

# No look-alike characters (0/O, 1/l/I), so a password read aloud or copied by hand works.
_TEMPORARY_ALPHABET = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def generate_temporary_password(groups: int = 3, group_size: int = 4) -> str:
    """A random password like 'k7Qm-xP4n-Hc9t' (about 70 bits), shown to an admin once."""
    return "-".join(
        "".join(secrets.choice(_TEMPORARY_ALPHABET) for _ in range(group_size))
        for _ in range(groups)
    )
