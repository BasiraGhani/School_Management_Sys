"""/users: user administration (FR-USR-1…4). Every endpoint needs `users:manage`; no delete."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status

from app.core.db import DbSession
from app.core.pagination import Page, Pagination, SortParam
from app.core.permissions import Permission, Role, require
from app.modules.users import service
from app.modules.users.models import User
from app.modules.users.schemas import (
    TemporaryPassword,
    UserCreate,
    UserCreated,
    UserRead,
    UserUpdate,
)

router = APIRouter(prefix="/users", tags=["users"])

UserManager = Annotated[User, Depends(require(Permission.USERS_MANAGE))]
UserId = Annotated[int, Path(ge=1)]


@router.get("", response_model=Page[UserRead])
def list_users(
    _: UserManager,
    db: DbSession,
    params: Pagination,
    q: Annotated[str | None, Query(max_length=100, description="Username or name contains")] = None,
    role: Role | None = None,
    is_active: bool | None = None,
    sort: SortParam = None,
) -> Page[UserRead]:
    """Sortable by username (default), full_name, created_at, last_login_at."""
    return service.list_users(db, params, q=q, role=role, is_active=is_active, sort=sort)


@router.post("", response_model=UserCreated, status_code=status.HTTP_201_CREATED)
def create_user(body: UserCreate, actor: UserManager, db: DbSession) -> UserCreated:
    """Create a user. The temporary password is returned once and must be changed at sign-in."""
    user, temporary = service.admin_create_user(db, actor, body)
    return UserCreated(user=service.user_read(user), temporary_password=temporary)


@router.get("/{user_id}", response_model=UserRead)
def read_user(user_id: UserId, _: UserManager, db: DbSession) -> UserRead:
    return service.user_read(service.get_user(db, user_id))


@router.patch("/{user_id}", response_model=UserRead)
def update_user(user_id: UserId, body: UserUpdate, actor: UserManager, db: DbSession) -> UserRead:
    """Change name, email, phone or roles (roles replace the current set)."""
    user = service.update_user(db, actor=actor, user=service.get_user(db, user_id), changes=body)
    return service.user_read(user)


@router.post("/{user_id}/activate", response_model=UserRead)
def activate_user(user_id: UserId, actor: UserManager, db: DbSession) -> UserRead:
    user = service.set_active(db, actor=actor, user=service.get_user(db, user_id), active=True)
    return service.user_read(user)


@router.post("/{user_id}/deactivate", response_model=UserRead)
def deactivate_user(user_id: UserId, actor: UserManager, db: DbSession) -> UserRead:
    """Users are deactivated, never deleted. Their sessions end immediately."""
    user = service.set_active(db, actor=actor, user=service.get_user(db, user_id), active=False)
    return service.user_read(user)


@router.post("/{user_id}/unlock", response_model=UserRead)
def unlock_user(user_id: UserId, actor: UserManager, db: DbSession) -> UserRead:
    """Lift a lockout after too many failed sign-ins, so the user can sign in at once."""
    user = service.unlock(db, actor=actor, user=service.get_user(db, user_id))
    return service.user_read(user)


@router.post("/{user_id}/reset-password", response_model=TemporaryPassword)
def reset_password(user_id: UserId, actor: UserManager, db: DbSession) -> TemporaryPassword:
    """Set a temporary password (returned once), require a change, end the user's sessions."""
    temporary = service.reset_password(db, actor=actor, user=service.get_user(db, user_id))
    return TemporaryPassword(temporary_password=temporary)
