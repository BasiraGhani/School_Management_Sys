"""Announcements (FR-ANN-1). The body is plain text with line breaks; show it as text."""

import datetime as dt
from typing import Annotated, Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationInfo,
    field_validator,
)
from pydantic_core import PydanticCustomError

from app.modules.announcements.models import Audience

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Body = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]


def _check_dates(published_at: dt.datetime | None, expires_at: dt.datetime | None) -> None:
    if published_at is not None and expires_at is not None and expires_at <= published_at:
        raise PydanticCustomError("end_before_start", "It expires before it is published.")


class AnnouncementCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Title
    body: Body
    audience: Audience
    published_at: AwareDatetime | None = Field(
        None, description="Shown from then on; null keeps it a draft."
    )
    expires_at: AwareDatetime | None = Field(None, description="No longer shown from then on.")

    @field_validator("expires_at")
    @classmethod
    def _after_publishing(
        cls, value: dt.datetime | None, info: ValidationInfo
    ) -> dt.datetime | None:
        _check_dates(info.data.get("published_at"), value)
        return value


class AnnouncementUpdate(BaseModel):
    """PATCH: omitted fields are unchanged; null clears the publish or expiry time."""

    model_config = ConfigDict(extra="forbid")

    title: Title | None = None
    body: Body | None = None
    audience: Audience | None = None
    published_at: AwareDatetime | None = None
    expires_at: AwareDatetime | None = None


class AnnouncementRead(BaseModel):
    id: int
    title: str
    body: str
    audience: Audience
    published_at: dt.datetime | None
    expires_at: dt.datetime | None
    state: Literal["draft", "scheduled", "live", "expired"]
    created_by: str
    created_at: dt.datetime
    updated_at: dt.datetime
