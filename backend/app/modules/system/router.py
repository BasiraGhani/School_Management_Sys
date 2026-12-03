from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.config import Settings
from app.core.deps import get_app_settings
from app.modules.system import service
from app.modules.system.schemas import HealthRead

router = APIRouter(tags=["system"])


@router.get("/health", response_model=HealthRead)
def health(settings: Annotated[Settings, Depends(get_app_settings)]) -> HealthRead:
    """Liveness check. Public: listed in the auth allowlist (ARCHITECTURE.md §4.4)."""
    return service.get_health(settings)
