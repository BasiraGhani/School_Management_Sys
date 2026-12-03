"""/settings: school profile, localisation, assessment rules, numbering, logo (FR-SET-1…4)."""

from typing import Annotated

from fastapi import APIRouter, Depends, File, Response, UploadFile

from app.core.db import DbSession
from app.core.deps import get_storage
from app.core.files import IMAGE_MAX_BYTES
from app.core.permissions import Permission, require
from app.core.storage import Storage
from app.modules.auth.dependencies import CurrentUser
from app.modules.settings import service
from app.modules.settings.schemas import LogoRead, PublicSettings, SchoolSettings, SettingsRead
from app.modules.users.models import User

router = APIRouter(prefix="/settings", tags=["settings"])

SettingsManager = Annotated[User, Depends(require(Permission.SETTINGS_MANAGE))]
FileStorage = Annotated[Storage, Depends(get_storage)]


@router.get("", response_model=SettingsRead)
def read_settings(_: CurrentUser, db: DbSession) -> SettingsRead:
    """All settings. Any signed-in user (the UI needs calendar, currency and language)."""
    return service.settings_read(db)


@router.get("/public", response_model=PublicSettings)
def read_public_settings(db: DbSession) -> PublicSettings:
    """Name, logo URL, default language and calendar, for the sign-in page. Public."""
    return service.public_settings(db)


@router.put("", response_model=SettingsRead)
def update_settings(body: SchoolSettings, actor: SettingsManager, db: DbSession) -> SettingsRead:
    """Replace all settings. Omitted fields go back to their defaults; `logo_url` is not sent."""
    return service.update_school_settings(db, actor=actor, new=body)


@router.post("/logo", response_model=LogoRead)
def upload_logo(
    actor: SettingsManager,
    db: DbSession,
    storage: FileStorage,
    file: Annotated[UploadFile, File(description="JPEG, PNG or WebP, at most 2 MB")],
) -> LogoRead:
    data = file.file.read(IMAGE_MAX_BYTES + 1)  # one byte more is enough to know it is too big
    return LogoRead(logo_url=service.save_logo(db, storage, actor=actor, data=data))


@router.get(
    "/logo",
    response_class=Response,
    responses={200: {"content": {"image/png": {}, "image/jpeg": {}, "image/webp": {}}}},
)
def read_logo(db: DbSession, storage: FileStorage) -> Response:
    """The logo image. Public, so the sign-in page can show it."""
    data, mime = service.read_logo(db, storage)
    return Response(
        content=data,
        media_type=mime,
        headers={
            # The URL carries ?v=<version>, so a new logo gets a new URL.
            "Cache-Control": "public, max-age=86400",
            "X-Content-Type-Options": "nosniff",
        },
    )
