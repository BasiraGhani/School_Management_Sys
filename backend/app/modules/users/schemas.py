"""User administration schemas (FR-USR-1…4). No schema ever carries a password hash."""

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.core.languages import Language
from app.core.permissions import Role

# Usernames are Latin letters, digits and . _ - (3 to 50), stored lower-case (D-028).
USERNAME_PATTERN = r"^[A-Za-z0-9._-]{3,50}$"

Username = Annotated[str, StringConstraints(strip_whitespace=True, pattern=USERNAME_PATTERN)]
FullName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]
Email = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"),
]
Phone = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=30)]
Roles = Annotated[list[Role], Field(min_length=1, max_length=len(Role))]


class UserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: Username
    full_name: FullName
    email: Email | None = None
    phone: Phone | None = None
    roles: Roles
    preferred_language: Language | None = None


class UserUpdate(BaseModel):
    """PATCH: omitted fields are unchanged; `null` clears email or phone."""

    model_config = ConfigDict(extra="forbid")

    full_name: FullName | None = None
    email: Email | None = None
    phone: Phone | None = None
    roles: Roles | None = None


class UserRead(BaseModel):
    id: int
    username: str
    full_name: str
    email: str | None
    phone: str | None
    preferred_language: Language | None
    roles: list[Role]
    is_active: bool
    must_change_password: bool
    last_login_at: datetime | None
    locked_until: datetime | None
    created_at: datetime
    updated_at: datetime


class UserCreated(BaseModel):
    user: UserRead
    temporary_password: str = Field(
        description="Shown once. The user must change it at first sign-in."
    )


class TemporaryPassword(BaseModel):
    temporary_password: str = Field(
        description="Shown once. The user must change it at next sign-in."
    )
