"""/announcements (FR-ANN-1): managed with `announcements:manage`; `/announcements/active`
is for any signed-in user and returns only what is meant for them."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Response, status

from app.core.db import DbSession
from app.core.pagination import Page, Pagination
from app.core.permissions import Permission, require
from app.modules.announcements import service
from app.modules.announcements.schemas import (
    AnnouncementCreate,
    AnnouncementRead,
    AnnouncementUpdate,
)
from app.modules.auth.dependencies import CurrentUser
from app.modules.users.models import User

router = APIRouter(prefix="/announcements", tags=["announcements"])

Manager = Annotated[User, Depends(require(Permission.ANNOUNCEMENTS_MANAGE))]
Id = Annotated[int, Path(ge=1)]


@router.get("/active", response_model=Page[AnnouncementRead])
def active(user: CurrentUser, db: DbSession, params: Pagination) -> Page[AnnouncementRead]:
    """Published and not expired, for all staff or (for teachers) for teachers; newest first."""
    return service.active(db, user, params)


@router.get("", response_model=Page[AnnouncementRead])
def list_announcements(_: Manager, db: DbSession, params: Pagination) -> Page[AnnouncementRead]:
    """Every announcement, drafts and expired ones included, newest first."""
    return service.list_announcements(db, params)


@router.post("", response_model=AnnouncementRead, status_code=status.HTTP_201_CREATED)
def create(body: AnnouncementCreate, actor: Manager, db: DbSession) -> AnnouncementRead:
    return service.announcement_read(service.create(db, actor=actor, data=body))


@router.get("/{announcement_id}", response_model=AnnouncementRead)
def read(announcement_id: Id, _: Manager, db: DbSession) -> AnnouncementRead:
    return service.announcement_read(service.get_announcement(db, announcement_id))


@router.patch("/{announcement_id}", response_model=AnnouncementRead)
def update(
    announcement_id: Id, body: AnnouncementUpdate, actor: Manager, db: DbSession
) -> AnnouncementRead:
    announcement = service.update(
        db,
        actor=actor,
        announcement=service.get_announcement(db, announcement_id),
        changes=body,
    )
    return service.announcement_read(announcement)


@router.delete(
    "/{announcement_id}", status_code=status.HTTP_204_NO_CONTENT, response_class=Response
)
def delete(announcement_id: Id, actor: Manager, db: DbSession) -> Response:
    service.delete(db, actor=actor, announcement=service.get_announcement(db, announcement_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
