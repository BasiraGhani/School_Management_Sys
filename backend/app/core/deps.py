"""Shared FastAPI dependencies."""

from typing import cast

from fastapi import Request
from sqlalchemy import Engine

from app.core.config import Settings
from app.core.ratelimit import RateLimiter
from app.core.storage import Storage


def get_app_settings(request: Request) -> Settings:
    """The settings the running app was created with."""
    return cast(Settings, request.app.state.settings)


def get_storage(request: Request) -> Storage:
    """File storage for uploads (LocalStorage under UPLOAD_DIR)."""
    return cast(Storage, request.app.state.storage)


def get_rate_limiter(request: Request) -> RateLimiter:
    """The app's in-memory rate limiter (sign-in, NFR-SEC-6)."""
    return cast(RateLimiter, request.app.state.rate_limiter)


def get_engine(request: Request) -> Engine:
    """The app's database engine, for work outside the request's session (backups)."""
    return cast(Engine, request.app.state.engine)
