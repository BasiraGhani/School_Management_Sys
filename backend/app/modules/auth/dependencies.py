"""Who is calling (FR-AUTH-5, ARCHITECTURE.md §4.1).

- `CurrentUser`: a signed-in, active user who does not have to change their password.
  Every protected endpoint uses this (P1-03 builds `require()` on it).
- `CurrentUserAllowingPasswordChange`: also accepts a user who must change their password.
  Only GET/PATCH /auth/me, POST /auth/change-password and POST /auth/logout use it.
"""

from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import Settings
from app.core.db import DbSession
from app.core.deps import get_app_settings
from app.core.errors import Forbidden, NotAuthenticated
from app.core.security import InvalidToken, decode_access_token
from app.modules.users.models import User

_bearer = HTTPBearer(auto_error=False, description="Access token from POST /auth/login")


def get_authenticated_user(
    db: DbSession,
    settings: Annotated[Settings, Depends(get_app_settings)],
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User:
    if credentials is None:
        raise NotAuthenticated()
    try:
        claims = decode_access_token(credentials.credentials, secret_key=settings.SECRET_KEY)
    except InvalidToken:
        raise NotAuthenticated("Invalid or expired access token.") from None
    user = db.get(User, claims.user_id)
    if user is None or not user.is_active:
        raise NotAuthenticated()
    return user


def get_current_user(user: Annotated[User, Depends(get_authenticated_user)]) -> User:
    if user.must_change_password:
        raise Forbidden("Change your password first.", code="password_change_required")
    return user


CurrentUserAllowingPasswordChange = Annotated[User, Depends(get_authenticated_user)]
CurrentUser = Annotated[User, Depends(get_current_user)]
