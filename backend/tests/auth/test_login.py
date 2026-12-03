from collections.abc import Callable, Iterator
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db, unit_of_work
from app.core.permissions import ROLE_PERMISSIONS, Role
from app.main import create_app
from app.modules.auth.models import RefreshToken
from tests.auth.helpers import (
    LOGIN,
    error_code,
    login,
    refresh_cookie_header,
    refresh_token_of,
)
from tests.conftest import DEFAULT_TEST_NOW, make_settings
from tests.factories import DEFAULT_PASSWORD, make_user


def test_login_returns_access_token_user_and_refresh_cookie(
    client: TestClient, db_session: Session
) -> None:
    make_user(db_session, username="zahra", roles=[Role.REGISTRAR, Role.TEACHER])

    response = login(client, "zahra")

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 15 * 60
    assert body["access_token"].count(".") == 2
    assert body["user"]["username"] == "zahra"
    assert body["user"]["roles"] == ["registrar", "teacher"]
    expected = ROLE_PERMISSIONS[Role.REGISTRAR] | ROLE_PERMISSIONS[Role.TEACHER]
    assert body["user"]["permissions"] == sorted(p.value for p in expected)
    assert "password_hash" not in str(body)
    assert refresh_token_of(response)


def test_username_is_matched_regardless_of_case(client: TestClient, db_session: Session) -> None:
    make_user(db_session, username="zahra")

    assert login(client, "  ZAHRA ").status_code == 200


def test_refresh_cookie_attributes_in_development(client: TestClient, db_session: Session) -> None:
    make_user(db_session, username="zahra")

    cookie = refresh_cookie_header(login(client, "zahra")).lower()

    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    assert "path=/api/v1/auth" in cookie
    assert f"max-age={14 * 24 * 60 * 60}" in cookie
    assert "secure" not in cookie


@pytest.fixture
def production_client(database_url: str, db_session: Session) -> Iterator[TestClient]:
    app = create_app(
        make_settings(ENV="production", SECRET_KEY="p" * 48, DATABASE_URL=database_url)
    )

    def override_get_db() -> Iterator[Session]:
        with unit_of_work(db_session):
            yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client


def test_refresh_cookie_is_secure_in_production(
    production_client: TestClient, db_session: Session
) -> None:
    make_user(db_session, username="zahra")

    cookie = refresh_cookie_header(login(production_client, "zahra")).lower()

    assert "; secure" in cookie
    assert "httponly" in cookie and "samesite=lax" in cookie and "path=/api/v1/auth" in cookie


def test_only_the_hash_of_the_refresh_token_is_stored(
    client: TestClient, db_session: Session
) -> None:
    user = make_user(db_session, username="zahra")

    token = refresh_token_of(login(client, "zahra"))

    stored = db_session.scalars(select(RefreshToken).where(RefreshToken.user_id == user.id)).one()
    assert stored.token_hash != token
    assert len(stored.token_hash) == 64
    assert token not in repr(stored)


def test_login_records_last_sign_in(
    client: TestClient, db_session: Session, frozen_clock: Callable[[datetime], None]
) -> None:
    user = make_user(db_session, username="zahra")

    login(client, "zahra")

    db_session.refresh(user)
    assert user.last_login_at == DEFAULT_TEST_NOW


def test_wrong_username_and_wrong_password_look_the_same(
    client: TestClient, db_session: Session
) -> None:
    make_user(db_session, username="zahra")

    wrong_user = login(client, "nobody")
    wrong_password = login(client, "zahra", "not-the-password")

    assert wrong_user.status_code == wrong_password.status_code == 401
    assert wrong_user.json() == wrong_password.json()
    assert error_code(wrong_user) == "invalid_credentials"
    assert "set-cookie" not in wrong_user.headers


def test_inactive_user_cannot_sign_in(client: TestClient, db_session: Session) -> None:
    make_user(db_session, username="zahra", is_active=False)

    response = login(client, "zahra")

    assert response.status_code == 401
    assert error_code(response) == "invalid_credentials"


@pytest.mark.parametrize(
    "body",
    [{}, {"username": "x"}, {"password": "x"}, {"username": "", "password": "x"},
     {"username": "x", "password": ""}, {"username": "x", "password": "x", "extra": 1}],
)  # fmt: skip
def test_malformed_login_is_a_validation_error(client: TestClient, body: dict[str, object]) -> None:
    response = client.post(LOGIN, json=body)

    assert response.status_code == 422
    assert error_code(response) == "validation_error"


# --- lockout ----------------------------------------------------------------------------------


def test_failed_attempts_are_counted_and_saved(client: TestClient, db_session: Session) -> None:
    user = make_user(db_session, username="zahra")

    for _ in range(3):
        assert login(client, "zahra", "wrong-password").status_code == 401

    db_session.refresh(user)
    assert user.failed_login_count == 3


def test_five_failures_lock_the_account_for_fifteen_minutes(
    client: TestClient, db_session: Session, frozen_clock: Callable[[datetime], None]
) -> None:
    make_user(db_session, username="zahra")

    codes = [error_code(login(client, "zahra", "wrong-password")) for _ in range(5)]
    assert codes == ["invalid_credentials"] * 4 + ["account_locked"]

    locked = login(client, "zahra", DEFAULT_PASSWORD)
    assert locked.status_code == 401
    assert error_code(locked) == "account_locked"
    assert locked.json()["error"]["details"]["locked_until"] == "2026-03-21T03:45:00Z"

    frozen_clock(DEFAULT_TEST_NOW + timedelta(minutes=14, seconds=59))
    assert error_code(login(client, "zahra")) == "account_locked"

    frozen_clock(DEFAULT_TEST_NOW + timedelta(minutes=15))
    assert login(client, "zahra").status_code == 200


def test_success_resets_the_failure_counter(client: TestClient, db_session: Session) -> None:
    user = make_user(db_session, username="zahra")

    for _ in range(4):
        login(client, "zahra", "wrong-password")
    assert login(client, "zahra").status_code == 200
    for _ in range(4):
        assert error_code(login(client, "zahra", "wrong-password")) == "invalid_credentials"

    db_session.refresh(user)
    assert user.failed_login_count == 4
    assert user.locked_until is None


def test_unknown_usernames_change_nothing(client: TestClient, db_session: Session) -> None:
    for _ in range(6):
        assert error_code(login(client, "ghost", "whatever")) == "invalid_credentials"
