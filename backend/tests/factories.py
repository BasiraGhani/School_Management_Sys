"""Test data builders (ARCHITECTURE.md §13). Tests build what they need; no seed data.

Hashing with Argon2 is deliberately slow, so factory users share one precomputed hash of
DEFAULT_PASSWORD unless a test passes its own password.
"""

from collections.abc import Iterable
from itertools import count

from sqlalchemy.orm import Session

from app.core.permissions import Role
from app.core.security import hash_password
from app.modules.users.models import User, UserRole

DEFAULT_PASSWORD = "correct-horse-battery"
_DEFAULT_HASH = hash_password(DEFAULT_PASSWORD)
_sequence = count(1)


def make_user(
    db: Session,
    *,
    username: str | None = None,
    full_name: str | None = None,
    roles: Iterable[Role] = (Role.REGISTRAR,),
    password: str | None = None,
    is_active: bool = True,
    must_change_password: bool = False,
) -> User:
    """A flushed user. Defaults: unique username, registrar, active, no forced password change."""
    n = next(_sequence)
    user = User(
        username=username or f"user{n}",
        full_name=full_name or f"Test User {n}",
        password_hash=_DEFAULT_HASH if password is None else hash_password(password),
        is_active=is_active,
        must_change_password=must_change_password,
        role_links=[UserRole(role=role) for role in sorted(set(roles))],
    )
    db.add(user)
    db.flush()
    return user


def make_users_for_every_role(db: Session) -> dict[Role, User]:
    """One user per role, named after it (admin, registrar, accountant, teacher)."""
    return {role: make_user(db, username=role.value, roles=[role]) for role in Role}
