from datetime import datetime
from typing import Any

from pydantic import BaseModel

from app.core.audit import AuditAction


class AuditActor(BaseModel):
    id: int
    username: str
    full_name: str


class AuditLogRead(BaseModel):
    id: int
    created_at: datetime
    user: AuditActor | None
    action: AuditAction
    entity_type: str
    entity_id: int | None
    summary: str
    changes: dict[str, Any] | None
    ip_address: str | None
