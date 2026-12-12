"""User business logic. Services never commit (ARCHITECTURE.md §2)."""

from collections.abc import Iterable
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import QueryableAttribute, Session

from app.core import audit
from app.core.audit import AuditAction
from app.core.errors import Conflict, NotFound, ValidationFailed
from app.core.languages import Language
from app.core.pagination import Page, PageParams, paginate, sort_order
from app.core.permissions import Role
from app.core.security import generate_temporary_password, hash_password, validate_password_policy
from app.core.text import LIKE_ESCAPE, contains_pattern
from app.modules.auth.models import RevokeReason
from app.modules.auth.sessions import revoke_all_sessions
from app.modules.users.models import User, UserRole, normalize_username
from app.modules.users.schemas import UserCreate, UserRead, UserUpdate

# What the audit log compares for a user (never the password hash).
AUDITED_FIELDS = (
    "username",
    "full_name",
    "email",
    "phone",
    "preferred_language",
    "roles",
    "is_active",
    "must_change_password",
)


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
    actor: User | None = None,
) -> User:
    """Create an active user with the given roles.

    Raises ValidationFailed for an empty username or name, no roles, or a password that
    breaks the policy; Conflict(code="duplicate") when the username is taken in any case.
    Records a `create` audit entry; `actor` is None for the command line.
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
    audit.record(
        db,
        actor,
        AuditAction.CREATE,
        "user",
        user.id,
        f"Created user '{user.username}' ({', '.join(sorted(role_set))})",
        changes=audit.diff({}, audit.snapshot(user, AUDITED_FIELDS)),
    )
    return user


# --- administration (P1-04) ---------------------------------------------------------------

SORTABLE_FIELDS: dict[str, QueryableAttribute[Any]] = {
    "username": User.username,
    "full_name": User.full_name,
    "created_at": User.created_at,
    "last_login_at": User.last_login_at,
}


def user_read(user: User) -> UserRead:
    """The public view of a user. Never includes the password hash."""
    return UserRead(
        id=user.id,
        username=user.username,
        full_name=user.full_name,
        email=user.email,
        phone=user.phone,
        preferred_language=user.preferred_language,
        roles=sorted(user.roles),
        is_active=user.is_active,
        must_change_password=user.must_change_password,
        last_login_at=user.last_login_at,
        locked_until=user.locked_until,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


def list_users(
    db: Session,
    params: PageParams,
    *,
    q: str | None = None,
    role: Role | None = None,
    is_active: bool | None = None,
    sort: str | None = None,
) -> Page[UserRead]:
    """Users matching the search (username or full name) and filters, one page."""
    stmt = select(User)
    if q and q.strip():
        pattern = contains_pattern(q.strip())
        stmt = stmt.where(
            or_(
                User.username.ilike(pattern, escape=LIKE_ESCAPE),
                User.full_name.ilike(pattern, escape=LIKE_ESCAPE),
            )
        )
    if role is not None:
        stmt = stmt.where(User.role_links.any(UserRole.role == role))
    if is_active is not None:
        stmt = stmt.where(User.is_active.is_(is_active))
    stmt = stmt.order_by(*sort_order(sort, SORTABLE_FIELDS, default="username"), User.id)
    return paginate(db, stmt, params).map(user_read)


def get_user(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise NotFound("User not found.")
    return user


def admin_create_user(db: Session, actor: User, data: UserCreate) -> tuple[User, str]:
    """Create a user with a generated temporary password they must change at first sign-in."""
    temporary = generate_temporary_password()
    user = create_user(
        db,
        username=data.username,
        full_name=data.full_name,
        password=temporary,
        roles=data.roles,
        must_change_password=True,
        email=data.email,
        phone=data.phone,
        preferred_language=data.preferred_language,
        actor=actor,
    )
    return user, temporary


def _other_active_admin_count(db: Session, user_id: int) -> int:
    """Active admins other than `user_id`. Locks those rows on PostgreSQL, so two admins
    cannot demote or deactivate each other at the same moment."""
    stmt = (
        select(User.id)
        .join(UserRole)
        .where(UserRole.role == Role.ADMIN, User.is_active.is_(True), User.id != user_id)
        .with_for_update(of=User)
    )
    return len(db.scalars(stmt).all())


def _ensure_another_admin_remains(db: Session, user: User) -> None:
    if user.is_active and Role.ADMIN in user.roles and _other_active_admin_count(db, user.id) == 0:
        raise Conflict(
            "This is the last active admin; make another user admin first.", code="last_admin"
        )


def update_user(db: Session, *, actor: User, user: User, changes: UserUpdate) -> User:
    """Change name, email, phone and roles. Refuses to remove the last active admin."""
    before = audit.snapshot(user, AUDITED_FIELDS)
    data = changes.model_dump(exclude_unset=True)
    for required in ("full_name", "roles"):
        if required in data and data[required] is None:
            raise ValidationFailed([{"field": required, "code": "required"}])

    if "roles" in data:
        new_roles = set(data.pop("roles"))
        if Role.ADMIN in user.roles and Role.ADMIN not in new_roles:
            _ensure_another_admin_remains(db, user)
        # Keep links for roles that stay; deleting and re-inserting the same (user, role)
        # in one flush would hit the unique constraint.
        user.role_links = [link for link in user.role_links if link.role in new_roles] + [
            UserRole(role=role) for role in sorted(new_roles - user.roles)
        ]

    for field, value in data.items():
        setattr(user, field, value)
    db.flush()
    changed = audit.diff(before, audit.snapshot(user, AUDITED_FIELDS))
    if changed:
        audit.record(
            db,
            actor,
            AuditAction.UPDATE,
            "user",
            user.id,
            f"Updated user '{user.username}'",
            changed,
        )
    return user


def set_active(db: Session, *, actor: User, user: User, active: bool) -> User:
    """Activate or deactivate. Deactivating ends the user's sessions."""
    was_active = user.is_active
    if active:
        user.is_active = True
    elif user.is_active:
        if user.id == actor.id:
            raise Conflict("You cannot deactivate your own account.", code="cannot_deactivate_self")
        _ensure_another_admin_remains(db, user)
        user.is_active = False
        revoke_all_sessions(db, user.id, RevokeReason.USER_INACTIVE)
    db.flush()
    if user.is_active != was_active:
        verb = "Activated" if user.is_active else "Deactivated"
        audit.record(
            db,
            actor,
            AuditAction.UPDATE,
            "user",
            user.id,
            f"{verb} user '{user.username}'",
            {"is_active": [was_active, user.is_active]},
        )
    return user


def unlock(db: Session, *, actor: User | None, user: User) -> User:
    """Lift a sign-in lockout (ARCHITECTURE.md §4.1) and reset the failure count, so the user
    can sign in at once. Nothing is recorded when there was nothing to lift."""
    if user.locked_until is None and user.failed_login_count == 0:
        return user
    was_locked = user.locked_until
    user.failed_login_count = 0
    user.locked_until = None
    db.flush()
    audit.record(
        db,
        actor,
        AuditAction.UPDATE,
        "user",
        user.id,
        f"Unlocked the sign-in of '{user.username}'",
        {"locked_until": [was_locked.isoformat() if was_locked else None, None]},
    )
    return user


def reset_password(db: Session, *, actor: User, user: User) -> str:
    """Set a new temporary password, require a change at next sign-in, clear any lockout,
    and end the user's sessions. Returns the temporary password (shown once)."""
    temporary = generate_temporary_password()
    was_forced = user.must_change_password
    user.password_hash = hash_password(temporary)
    user.must_change_password = True
    user.failed_login_count = 0
    user.locked_until = None
    revoke_all_sessions(db, user.id, RevokeReason.PASSWORD_RESET)
    db.flush()
    audit.record(
        db,
        actor,
        AuditAction.PASSWORD_CHANGE,
        "user",
        user.id,
        f"Reset the password of '{user.username}' to a temporary one",
        audit.diff({"must_change_password": was_forced}, {"must_change_password": True}),
    )
    return temporary
