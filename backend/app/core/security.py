"""Password hashing and policy (NFR-SEC-1). JWT helpers arrive in P1-02.

Hashes are Argon2id through pwdlib. Plaintext passwords are never stored, logged or put in
error messages; only the policy *codes* below are reported.
"""

from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher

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
