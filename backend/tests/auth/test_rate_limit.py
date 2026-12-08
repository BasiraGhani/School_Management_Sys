"""Sign-in rate limits (P9-02, NFR-SEC-6): per IP and per username on /auth/login, per IP on
/auth/refresh; 429 `rate_limited` in the error envelope with `Retry-After`."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.db import get_db, unit_of_work
from app.main import create_app
from tests.auth.helpers import REFRESH, error_code, login
from tests.conftest import make_settings
from tests.factories import make_user


@pytest.fixture
def limited(database_url: str, db_session: Session) -> Iterator[TestClient]:
    """A client whose app allows 4 sign-ins per IP, 2 per username and 3 refreshes per IP."""
    app = create_app(
        make_settings(
            DATABASE_URL=database_url,
            LOGIN_ATTEMPTS_PER_IP=4,
            LOGIN_ATTEMPTS_PER_USERNAME=2,
            REFRESH_ATTEMPTS_PER_IP=3,
            RATE_LIMIT_WINDOW_SECONDS=600,
        )
    )

    def override_get_db() -> Iterator[Session]:
        with unit_of_work(db_session):
            yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client


def test_exceeding_the_login_rate_returns_429_with_the_envelope(
    limited: TestClient, db_session: Session
) -> None:
    make_user(db_session, username="zahra")
    for _ in range(2):
        assert login(limited, "zahra", "wrong-password").status_code == 401

    response = login(limited, "zahra")

    assert response.status_code == 429
    assert response.json() == {
        "error": {
            "code": "rate_limited",
            "message": "Too many attempts. Try again later.",
            "details": {"retry_after": 600},
        }
    }
    assert response.headers["Retry-After"] == "600"


def test_the_username_limit_ignores_case_and_spaces(
    limited: TestClient, db_session: Session
) -> None:
    make_user(db_session, username="zahra")
    login(limited, "zahra", "wrong-password")
    login(limited, " ZAHRA", "wrong-password")

    assert error_code(login(limited, "Zahra")) == "rate_limited"


def test_the_ip_limit_covers_every_username(limited: TestClient, db_session: Session) -> None:
    for name in ("a1", "a2", "a3", "a4"):
        make_user(db_session, username=name)
        assert login(limited, name).status_code == 200
    make_user(db_session, username="a5")

    assert login(limited, "a5").status_code == 429


def test_a_limited_username_does_not_block_other_users(
    limited: TestClient, db_session: Session
) -> None:
    make_user(db_session, username="zahra")
    make_user(db_session, username="ali")
    for _ in range(3):
        login(limited, "zahra", "wrong-password")

    assert login(limited, "ali").status_code == 200


def test_exceeding_the_refresh_rate_returns_429(limited: TestClient) -> None:
    for _ in range(3):
        assert error_code(limited.post(REFRESH)) == "not_authenticated"

    response = limited.post(REFRESH)

    assert (response.status_code, error_code(response)) == (429, "rate_limited")
    assert int(response.headers["Retry-After"]) > 0


def test_the_default_limits_allow_ordinary_use(client: TestClient, db_session: Session) -> None:
    make_user(db_session, username="zahra")
    for _ in range(9):
        login(client, "zahra", "wrong-password")

    assert login(client, "zahra").status_code != 429
