"""Reading the audit log (FR-AUD-2). There is deliberately no way to change or delete it."""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import AuditAction, AuditLog
from app.core.errors import ValidationFailed
from app.core.pagination import Page, PageParams, paginate
from app.modules.audit.schemas import AuditActor, AuditLogRead


def _start_of_day(day: date, timezone: str) -> datetime:
    return datetime.combine(day, time.min, tzinfo=ZoneInfo(timezone))


def audit_log_read(entry: AuditLog) -> AuditLogRead:
    actor = entry.user
    return AuditLogRead(
        id=entry.id,
        created_at=entry.created_at,
        user=AuditActor(id=actor.id, username=actor.username, full_name=actor.full_name)
        if actor is not None
        else None,
        action=entry.action,
        entity_type=entry.entity_type,
        entity_id=entry.entity_id,
        summary=entry.summary,
        changes=entry.changes,
        ip_address=entry.ip_address,
    )


def list_audit_logs(
    db: Session,
    params: PageParams,
    *,
    timezone: str,
    user_id: int | None = None,
    action: AuditAction | None = None,
    entity_type: str | None = None,
    entity_id: int | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> Page[AuditLogRead]:
    """Newest first. `date_from`/`date_to` are whole days in the school time zone, inclusive."""
    if date_from is not None and date_to is not None and date_to < date_from:
        raise ValidationFailed([{"field": "date_to", "code": "before_date_from"}])

    stmt = select(AuditLog)
    if user_id is not None:
        stmt = stmt.where(AuditLog.user_id == user_id)
    if action is not None:
        stmt = stmt.where(AuditLog.action == action)
    if entity_type is not None:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
    if entity_id is not None:
        stmt = stmt.where(AuditLog.entity_id == entity_id)
    if date_from is not None:
        stmt = stmt.where(AuditLog.created_at >= _start_of_day(date_from, timezone))
    if date_to is not None:
        stmt = stmt.where(
            AuditLog.created_at < _start_of_day(date_to + timedelta(days=1), timezone)
        )
    stmt = stmt.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
    return paginate(db, stmt, params).map(audit_log_read)
