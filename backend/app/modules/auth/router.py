"""/auth endpoints. The refresh token travels only in an httpOnly cookie (ARCHITECTURE.md §4.1)."""

from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, Request, Response, status

from app.core.config import API_PREFIX, Settings
from app.core.db import DbSession
from app.core.deps import get_app_settings
from app.modules.auth import service
from app.modules.auth.dependencies import CurrentUserAllowingPasswordChange
from app.modules.auth.schemas import (
    ChangePasswordRequest,
    LoginRequest,
    MeRead,
    MeUpdate,
    TokenRead,
)

router = APIRouter(prefix="/auth", tags=["auth"])

REFRESH_COOKIE = "refresh_token"
REFRESH_COOKIE_PATH = f"{API_PREFIX}/auth"

AppSettings = Annotated[Settings, Depends(get_app_settings)]
RefreshCookie = Annotated[str | None, Cookie(alias=REFRESH_COOKIE)]


def _cookie_options(settings: Settings) -> dict[str, object]:
    return {
        "path": REFRESH_COOKIE_PATH,
        "httponly": True,
        "samesite": "lax",
        "secure": settings.is_production,
    }


def _set_refresh_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        REFRESH_COOKIE,
        token,
        max_age=settings.REFRESH_TOKEN_TTL_DAYS * 24 * 60 * 60,
        **_cookie_options(settings),  # type: ignore[arg-type]
    )


def _clear_refresh_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(REFRESH_COOKIE, **_cookie_options(settings))  # type: ignore[arg-type]


@router.post("/login", response_model=TokenRead)
def login(
    body: LoginRequest, request: Request, response: Response, db: DbSession, settings: AppSettings
) -> TokenRead:
    """Sign in with username and password. Public (ARCHITECTURE.md §4.4)."""
    session = service.login(
        db,
        username=body.username,
        password=body.password,
        settings=settings,
        user_agent=request.headers.get("user-agent"),
    )
    _set_refresh_cookie(response, session.refresh_token, settings)
    return service.token_read(session)


@router.post("/refresh", response_model=TokenRead)
def refresh(
    request: Request,
    response: Response,
    db: DbSession,
    settings: AppSettings,
    refresh_token: RefreshCookie = None,
) -> TokenRead:
    """Exchange the refresh cookie for a new access token and a new cookie. Public."""
    session = service.refresh(
        db,
        refresh_token=refresh_token,
        settings=settings,
        user_agent=request.headers.get("user-agent"),
    )
    _set_refresh_cookie(response, session.refresh_token, settings)
    return service.token_read(session)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
def logout(
    user: CurrentUserAllowingPasswordChange,
    db: DbSession,
    settings: AppSettings,
    refresh_token: RefreshCookie = None,
) -> Response:
    """End this session: revoke its refresh token and clear the cookie."""
    service.logout(db, user=user, refresh_token=refresh_token)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    _clear_refresh_cookie(response, settings)
    return response


@router.get("/me", response_model=MeRead)
def read_me(user: CurrentUserAllowingPasswordChange) -> MeRead:
    """The signed-in user, with roles and permissions."""
    return service.me_read(user)


@router.patch("/me", response_model=MeRead)
def update_me(body: MeUpdate, user: CurrentUserAllowingPasswordChange, db: DbSession) -> MeRead:
    """Change your own full name, phone or preferred language."""
    return service.me_read(service.update_me(db, user, body))


@router.post("/change-password", response_model=TokenRead)
def change_password(
    body: ChangePasswordRequest,
    request: Request,
    response: Response,
    user: CurrentUserAllowingPasswordChange,
    db: DbSession,
    settings: AppSettings,
) -> TokenRead:
    """Change your password. Other sessions are signed out; this one gets new tokens."""
    session = service.change_password(
        db,
        user=user,
        current_password=body.current_password,
        new_password=body.new_password,
        settings=settings,
        user_agent=request.headers.get("user-agent"),
    )
    _set_refresh_cookie(response, session.refresh_token, settings)
    return service.token_read(session)
