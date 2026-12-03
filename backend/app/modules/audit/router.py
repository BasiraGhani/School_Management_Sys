"""/audit-logs: read-only (FR-AUD-2, FR-AUD-3). Needs `audit:read`."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.audit import AuditAction
from app.core.config import Settings
from app.core.db import DbSession
from app.core.deps import get_app_settings
from app.core.pagination import Page, Pagination
from app.core.permissions import Permission, require
from app.modules.audit import service
from app.modules.audit.schemas import AuditLogRead

router = APIRouter(prefix="/audit-logs", tags=["audit"])


@router.get(
    "", response_model=Page[AuditLogRead], dependencies=[Depends(require(Permission.AUDIT_READ))]
)
def list_audit_logs(
    db: DbSession,
    params: Pagination,
    settings: Annotated[Settings, Depends(get_app_settings)],
    user_id: Annotated[int | None, Query(ge=1)] = None,
    action: AuditAction | None = None,
    entity_type: Annotated[str | None, Query(max_length=50)] = None,
    entity_id: Annotated[int | None, Query(ge=1)] = None,
    date_from: Annotated[date | None, Query(description="First day, school time zone")] = None,
    date_to: Annotated[date | None, Query(description="Last day, inclusive")] = None,
) -> Page[AuditLogRead]:
    """Audit records, newest first."""
    return service.list_audit_logs(
        db,
        params,
        timezone=settings.TIMEZONE,
        user_id=user_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        date_from=date_from,
        date_to=date_to,
    )
