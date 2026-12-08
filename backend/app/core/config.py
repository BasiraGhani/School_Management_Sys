"""Application settings, read from environment variables and an optional `.env` file."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

Environment = Literal["development", "test", "production"]

# Base path of the JSON API (ARCHITECTURE.md §3).
API_PREFIX = "/api/v1"

DEFAULT_SECRET_KEY = "dev-insecure-secret-key-change-me"

# Values that must never be used as the signing key in production.
KNOWN_INSECURE_SECRET_KEYS = frozenset(
    {
        "",
        DEFAULT_SECRET_KEY,
        "change-me",
        "changeme",
        "secret",
        "secret-key",
        "your-secret-key",
    }
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=True,
    )

    ENV: Environment = "development"
    DATABASE_URL: str = "sqlite:///./sayeq.db"
    SECRET_KEY: str = DEFAULT_SECRET_KEY
    CORS_ORIGINS: Annotated[list[str], NoDecode] = []
    ACCESS_TOKEN_TTL_MINUTES: int = 15
    REFRESH_TOKEN_TTL_DAYS: int = 14
    UPLOAD_DIR: Path = Path("./uploads")
    # Backups (P9-03): archives are written here, and only the newest BACKUP_KEEP are kept.
    BACKUP_DIR: Path = Path("./backups")
    BACKUP_KEEP: int = 14
    # PostgreSQL client programs used for backups (a full path if they are not on PATH).
    PG_DUMP: str = "pg_dump"
    PG_RESTORE: str = "pg_restore"
    TIMEZONE: str = "Asia/Kabul"

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        """Accept a comma-separated string as well as a list."""
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("ACCESS_TOKEN_TTL_MINUTES", "REFRESH_TOKEN_TTL_DAYS", "BACKUP_KEEP")
    @classmethod
    def _positive(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("must be a positive integer")
        return value

    @field_validator("TIMEZONE")
    @classmethod
    def _valid_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(f"unknown time zone: {value!r}") from exc
        return value

    @model_validator(mode="after")
    def _production_requires_secret(self) -> "Settings":
        if self.ENV == "production" and self.SECRET_KEY in KNOWN_INSECURE_SECRET_KEYS:
            raise ValueError("SECRET_KEY must be set to a non-default value in production")
        return self

    @property
    def is_production(self) -> bool:
        return self.ENV == "production"


@lru_cache
def get_settings() -> Settings:
    """Settings for the running process, read once."""
    return Settings()
