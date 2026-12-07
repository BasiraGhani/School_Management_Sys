"""/dashboard (FR-DSH-1): for any signed-in user; each block appears only with the permission
it needs (see the service)."""

from fastapi import APIRouter

from app.core.db import DbSession
from app.modules.auth.dependencies import CurrentUser
from app.modules.dashboard import service
from app.modules.dashboard.schemas import Dashboard

router = APIRouter(tags=["dashboard"])


@router.get("/dashboard", response_model=Dashboard)
def dashboard(user: CurrentUser, db: DbSession) -> Dashboard:
    """What the signed-in user should see first: school-wide blocks for the office, the
    teacher's own classes for a teacher."""
    return service.dashboard(db, user)
