"""Application settings, read from environment variables and an optional `.env` file."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

Environment = Literal["development", "test", "production"]

# Base path of the JSON API (ARCHITECTURE.md §3).
API_PREFIX = "/api/v1"

DEFAULT_SECRET_KEY = "dev-insecure-secret-key-change-me"

# A production signing key must be at least this long (`python -c "import secrets;
# print(secrets.token_urlsafe(48))"` gives 64 characters).
MIN_PRODUCTION_SECRET_LENGTH = 32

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
    # Sign-in rate limits (NFR-SEC-6): attempts allowed per key in RATE_LIMIT_WINDOW_SECONDS.
    RATE_LIMIT_WINDOW_SECONDS: int = 300
    LOGIN_ATTEMPTS_PER_IP: int = 30
    LOGIN_ATTEMPTS_PER_USERNAME: int = 10
    REFRESH_ATTEMPTS_PER_IP: int = 120

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        """Accept a comma-separated string as well as a list."""
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("CORS_ORIGINS")
    @classmethod
    def _exact_origins(cls, value: list[str]) -> list[str]:
        """Only exact origins (`scheme://host[:port]`): no wildcard, path or trailing slash."""
        for origin in value:
            parts = urlsplit(origin)
            if (
                parts.scheme not in ("http", "https")
                or not parts.hostname
                or "*" in origin
                or parts.path
                or parts.query
                or parts.fragment
            ):
                raise ValueError(f"not an exact origin: {origin!r}")
        return value

    @field_validator(
        "ACCESS_TOKEN_TTL_MINUTES",
        "REFRESH_TOKEN_TTL_DAYS",
        "RATE_LIMIT_WINDOW_SECONDS",
        "LOGIN_ATTEMPTS_PER_IP",
        "LOGIN_ATTEMPTS_PER_USERNAME",
        "REFRESH_ATTEMPTS_PER_IP",
        "BACKUP_KEEP",
    )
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
    def _production_checks(self) -> "Settings":
        """Refuse to start in production with a weak key or a plain-HTTP origin (NFR-SEC-4).
        Secure cookies, HSTS and disabled API docs follow from ENV=production itself."""
        if self.ENV != "production":
            return self
        if self.SECRET_KEY in KNOWN_INSECURE_SECRET_KEYS:
            raise ValueError("SECRET_KEY must be set to a non-default value in production")
        if len(self.SECRET_KEY) < MIN_PRODUCTION_SECRET_LENGTH:
            raise ValueError(
                f"SECRET_KEY must be at least {MIN_PRODUCTION_SECRET_LENGTH} characters "
                "in production"
            )
        insecure = [o for o in self.CORS_ORIGINS if not o.startswith("https://")]
        if insecure:
            raise ValueError(f"CORS_ORIGINS must use https in production: {insecure}")
        return self

    @property
    def is_production(self) -> bool:
        return self.ENV == "production"


@lru_cache
def get_settings() -> Settings:
    """Settings for the running process, read once."""
    return Settings()
