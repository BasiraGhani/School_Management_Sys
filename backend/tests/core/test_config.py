import pytest
from pydantic import ValidationError

from app.core.config import DEFAULT_SECRET_KEY
from tests.conftest import make_settings


def test_defaults() -> None:
    settings = make_settings()

    assert settings.DATABASE_URL.startswith("sqlite")
    assert settings.ACCESS_TOKEN_TTL_MINUTES == 15
    assert settings.REFRESH_TOKEN_TTL_DAYS == 14
    assert settings.TIMEZONE == "Asia/Kabul"
    assert settings.UPLOAD_DIR.as_posix() == "uploads"
    assert settings.CORS_ORIGINS == []


@pytest.mark.parametrize("secret", ["", DEFAULT_SECRET_KEY, "change-me", "secret"])
def test_production_refuses_missing_or_default_secret(secret: str) -> None:
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        make_settings(ENV="production", SECRET_KEY=secret)


def test_production_refuses_unset_secret() -> None:
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        make_settings(ENV="production")


def test_production_accepts_real_secret() -> None:
    settings = make_settings(ENV="production", SECRET_KEY="a-strong-production-secret")

    assert settings.is_production


def test_default_secret_allowed_outside_production() -> None:
    assert make_settings(ENV="development").SECRET_KEY == DEFAULT_SECRET_KEY


def test_cors_origins_accept_comma_separated_string() -> None:
    settings = make_settings(CORS_ORIGINS="http://localhost:5173, http://school.lan ,")

    assert settings.CORS_ORIGINS == ["http://localhost:5173", "http://school.lan"]


def test_settings_read_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORS_ORIGINS", "http://a.test,http://b.test")
    monkeypatch.setenv("ACCESS_TOKEN_TTL_MINUTES", "30")

    settings = make_settings()

    assert settings.CORS_ORIGINS == ["http://a.test", "http://b.test"]
    assert settings.ACCESS_TOKEN_TTL_MINUTES == 30


def test_unknown_timezone_rejected() -> None:
    with pytest.raises(ValidationError, match="time zone"):
        make_settings(TIMEZONE="Mars/Olympus")


@pytest.mark.parametrize(
    "field", ["ACCESS_TOKEN_TTL_MINUTES", "REFRESH_TOKEN_TTL_DAYS", "BACKUP_KEEP"]
)
def test_token_lifetimes_must_be_positive(field: str) -> None:
    with pytest.raises(ValidationError):
        make_settings(**{field: 0})


def test_unknown_env_rejected() -> None:
    with pytest.raises(ValidationError):
        make_settings(ENV="staging")
