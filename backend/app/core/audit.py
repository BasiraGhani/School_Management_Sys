"""Audit log (FR-AUD-1…3, ARCHITECTURE.md §12).

Services call `record()` for every mutation, in the same transaction, so a failed request
leaves no record (and an error raised with `keep_changes=True`, such as a failed sign-in,
keeps its record). Records are never updated or deleted by the application.

    audit.record(db, actor, AuditAction.UPDATE, "user", user.id, "Changed roles of 'karim'",
                 changes=audit.diff(before, after))

Secrets never reach a record: `diff()` and `record()` drop secret fields (passwords, tokens,
hashes; see `is_secret_field`) at any depth (CLAUDE.md rule 26).
"""

from collections.abc import Iterable, Mapping
from datetime import date, datetime, time
from enum import Enum, StrEnum
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, Session, mapped_column, relationship

from app.core import clock
from app.core.db import Base
from app.core.request_context import client_ip
from app.core.types import UTCDateTime, str_enum

if TYPE_CHECKING:
    from app.modules.users.models import User

SUMMARY_MAX = 500
# Field names that hold secrets. Names are matched exactly or by suffix, not by substring, so
# a flag such as `must_change_password` is still recorded.
_SECRET_NAMES = frozenset(
    {
        "password",
        "current_password",
        "new_password",
        "temporary_password",
        "token",
        "access_token",
        "refresh_token",
        "secret",
        "secret_key",
    }
)
_SECRET_SUFFIXES = ("_hash", "_token", "_secret")


class AuditAction(StrEnum):
    """Verbs from ARCHITECTURE.md §12."""

    CREATE = "create"
    UPDATE = "update"
    DELETE = "delete"
    VOID = "void"
    LOCK = "lock"
    UNLOCK = "unlock"
    OVERRIDE = "override"
    LOGIN = "login"
    LOGIN_FAILED = "login_failed"
    LOGOUT = "logout"
    PASSWORD_CHANGE = "password_change"
    GENERATE = "generate"
    FINALIZE = "finalize"
    PROMOTE = "promote"
    IMPORT = "import"
    BACKUP = "backup"
    DOWNLOAD = "download"


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_logs_entity", "entity_type", "entity_id"),
        Index("ix_audit_logs_created_at", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=clock.now_utc)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    action: Mapped[AuditAction] = mapped_column(str_enum(AuditAction, length=30), index=True)
    entity_type: Mapped[str] = mapped_column(String(50), index=True)
    entity_id: Mapped[int | None] = mapped_column(Integer)
    summary: Mapped[str] = mapped_column(String(SUMMARY_MAX))
    changes: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    ip_address: Mapped[str | None] = mapped_column(String(45))

    user: Mapped["User | None"] = relationship(lazy="joined")


def is_secret_field(name: str) -> bool:
    lowered = name.lower()
    return lowered in _SECRET_NAMES or lowered.endswith(_SECRET_SUFFIXES)


def _jsonable(value: Any) -> Any:
    """Values as JSON: enums by value, dates and times ISO, sets sorted, secrets dropped."""
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, datetime | date | time):
        return value.isoformat()
    if isinstance(value, set | frozenset):
        return sorted(_jsonable(v) for v in value)
    if isinstance(value, list | tuple):
        return [_jsonable(v) for v in value]
    if isinstance(value, Mapping):
        return {str(k): _jsonable(v) for k, v in value.items() if not is_secret_field(str(k))}
    return value


def snapshot(obj: object, fields: Iterable[str]) -> dict[str, Any]:
    """Current values of `fields` on `obj`, ready for `diff()`."""
    return {field: _jsonable(getattr(obj, field)) for field in fields}


def diff(
    old: Mapping[str, Any], new: Mapping[str, Any], fields: Iterable[str] | None = None
) -> dict[str, list[Any]]:
    """`{field: [old, new]}` for every field whose value changed. Secret fields are skipped."""
    names = list(fields) if fields is not None else sorted(set(old) | set(new))
    changes: dict[str, list[Any]] = {}
    for name in names:
        if is_secret_field(name):
            continue
        before, after = _jsonable(old.get(name)), _jsonable(new.get(name))
        if before != after:
            changes[name] = [before, after]
    return changes


def record(
    db: Session,
    actor: "User | None",
    action: AuditAction,
    entity_type: str,
    entity_id: int | None,
    summary: str,
    changes: Mapping[str, Any] | None = None,
) -> AuditLog:
    """Add one audit record to the current transaction. `actor` is None for system actions
    (CLI) and for failed sign-ins with an unknown username."""
    entry = AuditLog(
        user_id=actor.id if actor is not None else None,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        summary=summary[:SUMMARY_MAX],
        changes=_jsonable(changes) if changes else None,
        ip_address=client_ip.get(),
    )
    db.add(entry)
    db.flush()
    return entry
