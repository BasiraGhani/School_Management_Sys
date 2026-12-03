from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.core.languages import Language
from app.core.permissions import Permission, Role

# Upper bounds keep absurd inputs away from the password hasher and the database.
Username = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
Password = Annotated[str, Field(min_length=1, max_length=256)]


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: Username
    password: Password


class ChangePasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: Password
    new_password: Password


class MeUpdate(BaseModel):
    """PATCH /auth/me: only these fields; omitted fields are unchanged."""

    model_config = ConfigDict(extra="forbid")

    full_name: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]
        | None
    ) = None
    phone: Annotated[str, StringConstraints(strip_whitespace=True, max_length=30)] | None = None
    preferred_language: Language | None = None


class MeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    full_name: str
    email: str | None
    phone: str | None
    preferred_language: Language | None
    must_change_password: bool
    last_login_at: datetime | None
    roles: list[Role]
    permissions: list[Permission] = Field(
        description="Union of the permissions of all the user's roles (ARCHITECTURE.md §4.2)."
    )


class TokenRead(BaseModel):
    """Returned by login, refresh and change-password. The refresh token is in a cookie."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = Field(description="Access-token lifetime in seconds.")
    user: MeRead
