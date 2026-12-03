"""Shared FastAPI dependencies."""

from typing import cast

from fastapi import Request

from app.core.config import Settings


def get_app_settings(request: Request) -> Settings:
    """The settings the running app was created with."""
    return cast(Settings, request.app.state.settings)
