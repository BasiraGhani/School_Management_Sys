"""Announcements (FR-ANN-1). Services never commit.

An announcement is a draft until it has a publish time; it is shown from that time until its
expiry time (if any). `all_staff` ones are for every signed-in user, `teachers` ones only for
users with the teacher role.
"""

import datetime as dt
from typing import Any, Literal

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.core import audit, clock
from app.core.audit import AuditAction
from app.core.errors import NotFound, ValidationFailed
from app.core.pagination import Page, PageParams, paginate
from app.core.permissions import Role
from app.modules.announcements.models import Announcement, Audience
from app.modules.announcements.schemas import (
    AnnouncementCreate,
    AnnouncementRead,
    AnnouncementUpdate,
)
from app.modules.users.models import User

FIELDS = ("title", "body", "audience", "published_at", "expires_at")


def state(a: Announcement, now: dt.datetime) -> Literal["draft", "scheduled", "live", "expired"]:
    if a.published_at is None:
        return "draft"
    if a.expires_at is not None and a.expires_at <= now:
        return "expired"
    return "scheduled" if a.published_at > now else "live"


def announcement_read(a: Announcement) -> AnnouncementRead:
    return AnnouncementRead(
        id=a.id,
        title=a.title,
        body=a.body,
        audience=a.audience,
        published_at=a.published_at,
        expires_at=a.expires_at,
        state=state(a, clock.now_utc()),
        created_by=a.creator.full_name,
        created_at=a.created_at,
        updated_at=a.updated_at,
    )


def _query() -> Any:
    return select(Announcement).options(selectinload(Announcement.creator))


def get_announcement(db: Session, announcement_id: int) -> Announcement:
    found: Announcement | None = db.scalars(
        _query().where(Announcement.id == announcement_id)
    ).one_or_none()
    if found is None:
        raise NotFound("Announcement not found.")
    return found


def list_announcements(db: Session, params: PageParams) -> Page[AnnouncementRead]:
    """Newest first."""
    stmt = _query().order_by(Announcement.created_at.desc(), Announcement.id.desc())
    return paginate(db, stmt, params).map(announcement_read)


def active(db: Session, user: User, params: PageParams) -> Page[AnnouncementRead]:
    """Published, not expired, and for the user's audience; latest published first."""
    now = clock.now_utc()
    audiences = [Audience.ALL_STAFF]
    if Role.TEACHER in user.roles:
        audiences.append(Audience.TEACHERS)
    stmt = (
        _query()
        .where(
            Announcement.published_at.is_not(None),
            Announcement.published_at <= now,
            or_(Announcement.expires_at.is_(None), Announcement.expires_at > now),
            Announcement.audience.in_(audiences),
        )
        .order_by(Announcement.published_at.desc(), Announcement.id.desc())
    )
    return paginate(db, stmt, params).map(announcement_read)


def create(db: Session, *, actor: User, data: AnnouncementCreate) -> Announcement:
    a = Announcement(**data.model_dump(), created_by=actor.id)
    db.add(a)
    db.flush()
    audit.record(
        db,
        actor,
        AuditAction.CREATE,
        "announcement",
        a.id,
        f"Created announcement '{a.title}'",
        audit.diff({}, audit.snapshot(a, FIELDS)),
    )
    return get_announcement(db, a.id)


def update(
    db: Session, *, actor: User, announcement: Announcement, changes: AnnouncementUpdate
) -> Announcement:
    values = changes.model_dump(exclude_unset=True)
    for required in ("title", "body", "audience"):
        if required in values and values[required] is None:
            raise ValidationFailed([{"field": required, "code": "required"}])
    published = values.get("published_at", announcement.published_at)
    expires = values.get("expires_at", announcement.expires_at)
    if published is not None and expires is not None and expires <= published:
        raise ValidationFailed([{"field": "expires_at", "code": "end_before_start"}])
    before = audit.snapshot(announcement, FIELDS)
    for field, value in values.items():
        setattr(announcement, field, value)
    db.flush()
    changed = audit.diff(before, audit.snapshot(announcement, FIELDS))
    if changed:
        audit.record(
            db,
            actor,
            AuditAction.UPDATE,
            "announcement",
            announcement.id,
            f"Updated announcement '{announcement.title}'",
            changed,
        )
    return get_announcement(db, announcement.id)


def delete(db: Session, *, actor: User, announcement: Announcement) -> None:
    snapshot = audit.snapshot(announcement, FIELDS)
    announcement_id, title = announcement.id, announcement.title
    db.delete(announcement)
    db.flush()
    audit.record(
        db,
        actor,
        AuditAction.DELETE,
        "announcement",
        announcement_id,
        f"Deleted announcement '{title}'",
        audit.diff(snapshot, {}),
    )
