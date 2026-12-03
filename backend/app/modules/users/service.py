"""User business logic. Services never commit (ARCHITECTURE.md §2)."""

from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import Conflict, ValidationFailed
from app.core.languages import Language
from app.core.permissions import Role
from app.core.security import hash_password, validate_password_policy
from app.modules.users.models import User, UserRole, normalize_username


def get_user_by_username(db: Session, username: str) -> User | None:
    stmt = select(User).where(User.username == normalize_username(username))
    return db.scalars(stmt).one_or_none()


def create_user(
    db: Session,
    *,
    username: str,
    full_name: str,
    password: str,
    roles: Iterable[Role],
    must_change_password: bool = True,
    email: str | None = None,
    phone: str | None = None,
    preferred_language: Language | None = None,
) -> User:
    """Create an active user with the given roles.

    Raises ValidationFailed for an empty username or name, no roles, or a password that
    breaks the policy; Conflict(code="duplicate") when the username is taken in any case.
    The audit record is added once the audit log exists (P1-05).
    """
    normalized = normalize_username(username)
    role_set = set(roles)

    problems: list[dict[str, str]] = []
    if not normalized:
        problems.append({"field": "username", "code": "required"})
    if not full_name.strip():
        problems.append({"field": "full_name", "code": "required"})
    if not role_set:
        problems.append({"field": "roles", "code": "required"})
    problems += [
        {"field": "password", "code": code}
        for code in validate_password_policy(password, normalized)
    ]
    if problems:
        raise ValidationFailed(problems)

    if get_user_by_username(db, normalized) is not None:
        raise Conflict(
            "A user with this username already exists.",
            code="duplicate",
            details={"field": "username"},
        )

    user = User(
        username=normalized,
        full_name=full_name.strip(),
        password_hash=hash_password(password),
        must_change_password=must_change_password,
        email=email,
        phone=phone,
        preferred_language=preferred_language,
        role_links=[UserRole(role=role) for role in sorted(role_set)],
    )
    db.add(user)
    db.flush()
    return user
