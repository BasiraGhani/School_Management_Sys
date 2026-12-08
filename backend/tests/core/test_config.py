import pytest
from pydantic import ValidationError

from app.core.config import DEFAULT_SECRET_KEY, MIN_PRODUCTION_SECRET_LENGTH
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


STRONG = "k3Vq9-zP0xLw7RtYb2NcJ8mHs4UeD6aF"


def test_production_accepts_real_secret() -> None:
    settings = make_settings(ENV="production", SECRET_KEY=STRONG)

    assert settings.is_production


def test_production_refuses_a_short_secret() -> None:
    with pytest.raises(ValidationError, match="at least"):
        make_settings(ENV="production", SECRET_KEY=STRONG[: MIN_PRODUCTION_SECRET_LENGTH - 1])


def test_production_origins_must_use_https() -> None:
    with pytest.raises(ValidationError, match="https"):
        make_settings(ENV="production", SECRET_KEY=STRONG, CORS_ORIGINS="http://school.lan")

    allowed = make_settings(ENV="production", SECRET_KEY=STRONG, CORS_ORIGINS="https://school.lan")

    assert allowed.CORS_ORIGINS == ["https://school.lan"]


@pytest.mark.parametrize(
    "origin", ["*", "https://*.school.lan", "https://school.lan/", "school.lan", "ftp://x.lan"]
)
def test_cors_origins_must_be_exact(origin: str) -> None:
    with pytest.raises(ValidationError, match="exact origin"):
        make_settings(CORS_ORIGINS=origin)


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
    "field",
    [
        "ACCESS_TOKEN_TTL_MINUTES",
        "REFRESH_TOKEN_TTL_DAYS",
        "RATE_LIMIT_WINDOW_SECONDS",
        "LOGIN_ATTEMPTS_PER_IP",
        "LOGIN_ATTEMPTS_PER_USERNAME",
        "REFRESH_ATTEMPTS_PER_IP",
        "BACKUP_KEEP",
    ],
)
def test_durations_and_limits_must_be_positive(field: str) -> None:
    with pytest.raises(ValidationError):
        make_settings(**{field: 0})


def test_unknown_env_rejected() -> None:
    with pytest.raises(ValidationError):
        make_settings(ENV="staging")
