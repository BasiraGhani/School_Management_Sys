"""Access tokens, refresh rotation, reuse detection and logout."""

import base64
import json
from collections.abc import Callable
from datetime import datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import create_access_token
from tests.auth.helpers import (
    LOGOUT,
    ME,
    REFRESH,
    bearer,
    error_code,
    login,
    refresh_cookie_header,
    refresh_token_of,
    use_refresh_token,
)
from tests.conftest import DEFAULT_TEST_NOW
from tests.factories import make_user

SECRET = "dev-insecure-secret-key-change-me"  # test settings use the default key


# --- access tokens ----------------------------------------------------------------------------


def test_access_token_carries_the_documented_claims(
    client: TestClient, db_session: Session, frozen_clock: Callable[[datetime], None]
) -> None:
    user = make_user(db_session, username="zahra")

    token = login(client, "zahra").json()["access_token"]

    claims = jwt.decode(token, SECRET, algorithms=["HS256"], options={"verify_exp": False})
    assert jwt.get_unverified_header(token)["alg"] == "HS256"
    assert claims == {
        "sub": str(user.id),
        "roles": ["registrar"],
        "iat": int(DEFAULT_TEST_NOW.timestamp()),
        "exp": int((DEFAULT_TEST_NOW + timedelta(minutes=15)).timestamp()),
    }


def test_access_token_works_until_it_expires(
    client: TestClient, db_session: Session, frozen_clock: Callable[[datetime], None]
) -> None:
    make_user(db_session, username="zahra")
    token = login(client, "zahra").json()["access_token"]

    frozen_clock(DEFAULT_TEST_NOW + timedelta(minutes=14, seconds=59))
    assert client.get(ME, headers=bearer(token)).status_code == 200

    frozen_clock(DEFAULT_TEST_NOW + timedelta(minutes=15))
    expired = client.get(ME, headers=bearer(token))
    assert expired.status_code == 401
    assert error_code(expired) == "not_authenticated"


def _tamper(token: str) -> str:
    header, payload, signature = token.split(".")
    claims = json.loads(base64.urlsafe_b64decode(payload + "=="))
    claims["roles"] = ["admin"]
    forged = base64.urlsafe_b64encode(json.dumps(claims).encode()).rstrip(b"=").decode()
    return f"{header}.{forged}.{signature}"


def _unsigned(token: str) -> str:
    _, payload, _ = token.split(".")
    header = base64.urlsafe_b64encode(b'{"alg":"none","typ":"JWT"}').rstrip(b"=").decode()
    return f"{header}.{payload}."


def _bad_signature(token: str) -> str:
    replacement = "BBBB" if token.endswith("AAAA") else "AAAA"
    return token[:-4] + replacement


@pytest.mark.parametrize(
    "spoil",
    [
        pytest.param(_tamper, id="payload changed"),
        pytest.param(_unsigned, id="alg none"),
        pytest.param(_bad_signature, id="bad signature"),
        pytest.param(lambda t: "not-a-jwt", id="garbage"),
    ],
)  # fmt: skip
def test_tampered_or_malformed_tokens_are_rejected(
    client: TestClient, db_session: Session, spoil: Callable[[str], str]
) -> None:
    make_user(db_session, username="zahra")
    token = login(client, "zahra").json()["access_token"]

    response = client.get(ME, headers=bearer(spoil(token)))

    assert response.status_code == 401
    assert error_code(response) == "not_authenticated"


def test_token_signed_with_another_key_is_rejected(client: TestClient, db_session: Session) -> None:
    user = make_user(db_session, username="zahra")
    forged, _ = create_access_token(user.id, ["admin"], secret_key="x" * 40, ttl_minutes=15)

    assert client.get(ME, headers=bearer(forged)).status_code == 401


def test_missing_or_non_bearer_authorization_is_rejected(client: TestClient) -> None:
    assert error_code(client.get(ME)) == "not_authenticated"
    assert client.get(ME, headers={"Authorization": "Basic dXNlcjpwYXNz"}).status_code == 401


def test_deactivated_user_loses_access_on_the_next_request(
    client: TestClient, db_session: Session
) -> None:
    user = make_user(db_session, username="zahra")
    token = login(client, "zahra").json()["access_token"]

    user.is_active = False
    db_session.flush()

    assert client.get(ME, headers=bearer(token)).status_code == 401


# --- refresh ----------------------------------------------------------------------------------


def test_refresh_rotates_the_cookie_and_returns_a_new_access_token(
    client: TestClient, db_session: Session, frozen_clock: Callable[[datetime], None]
) -> None:
    make_user(db_session, username="zahra")
    first = login(client, "zahra")

    frozen_clock(DEFAULT_TEST_NOW + timedelta(minutes=20))  # access token has expired
    rotated = client.post(REFRESH)

    assert rotated.status_code == 200
    assert refresh_token_of(rotated) != refresh_token_of(first)
    assert "httponly" in refresh_cookie_header(rotated).lower()
    new_access = rotated.json()["access_token"]
    assert client.get(ME, headers=bearer(new_access)).status_code == 200


def test_old_refresh_token_is_rejected_after_rotation(
    client: TestClient, db_session: Session
) -> None:
    make_user(db_session, username="zahra")
    old = refresh_token_of(login(client, "zahra"))
    assert client.post(REFRESH).status_code == 200

    use_refresh_token(client, old)
    response = client.post(REFRESH)

    assert response.status_code == 401
    assert error_code(response) == "not_authenticated"


def test_reusing_a_refresh_token_revokes_every_session_of_the_user(
    client: TestClient, db_session: Session
) -> None:
    make_user(db_session, username="zahra")
    session_a = refresh_token_of(login(client, "zahra"))  # e.g. office PC
    session_b = refresh_token_of(login(client, "zahra"))  # e.g. phone

    use_refresh_token(client, session_a)
    session_a2 = refresh_token_of(client.post(REFRESH))

    use_refresh_token(client, session_a)  # replayed (stolen) token
    assert client.post(REFRESH).status_code == 401

    for token in (session_a2, session_b):
        use_refresh_token(client, token)
        assert client.post(REFRESH).status_code == 401


def test_refresh_without_a_cookie_or_with_an_unknown_one_fails(client: TestClient) -> None:
    use_refresh_token(client, None)
    assert error_code(client.post(REFRESH)) == "not_authenticated"

    use_refresh_token(client, "never-issued")
    assert error_code(client.post(REFRESH)) == "not_authenticated"


def test_refresh_token_expires_after_fourteen_days(
    client: TestClient, db_session: Session, frozen_clock: Callable[[datetime], None]
) -> None:
    make_user(db_session, username="zahra")
    login(client, "zahra")

    frozen_clock(DEFAULT_TEST_NOW + timedelta(days=14))

    assert client.post(REFRESH).status_code == 401


def test_refresh_fails_for_a_deactivated_user(client: TestClient, db_session: Session) -> None:
    user = make_user(db_session, username="zahra")
    login(client, "zahra")
    user.is_active = False
    db_session.flush()

    assert client.post(REFRESH).status_code == 401


# --- logout -----------------------------------------------------------------------------------


def test_logout_revokes_the_session_and_clears_the_cookie(
    client: TestClient, db_session: Session
) -> None:
    make_user(db_session, username="zahra")
    signed_in = login(client, "zahra")
    token = refresh_token_of(signed_in)

    response = client.post(LOGOUT, headers=bearer(signed_in.json()["access_token"]))

    assert response.status_code == 204
    cleared = refresh_cookie_header(response).lower()
    assert "max-age=0" in cleared and "path=/api/v1/auth" in cleared
    use_refresh_token(client, token)
    assert client.post(REFRESH).status_code == 401


def test_logout_needs_a_signed_in_user(client: TestClient) -> None:
    assert client.post(LOGOUT).status_code == 401


def test_logout_does_not_revoke_another_users_session(
    client: TestClient, db_session: Session
) -> None:
    make_user(db_session, username="zahra")
    make_user(db_session, username="karim")
    zahra_refresh = refresh_token_of(login(client, "zahra"))
    karim_access = login(client, "karim").json()["access_token"]

    use_refresh_token(client, zahra_refresh)
    client.post(LOGOUT, headers=bearer(karim_access))

    use_refresh_token(client, zahra_refresh)
    assert client.post(REFRESH).status_code == 200


def test_a_logged_out_token_presented_later_does_not_end_other_sessions(
    client: TestClient, db_session: Session
) -> None:
    make_user(db_session, username="zahra")
    old_device = login(client, "zahra")
    old_refresh = refresh_token_of(old_device)
    client.post(LOGOUT, headers=bearer(old_device.json()["access_token"]))
    current = refresh_token_of(login(client, "zahra"))

    use_refresh_token(client, old_refresh)  # e.g. a stale browser tab
    assert client.post(REFRESH).status_code == 401

    use_refresh_token(client, current)
    assert client.post(REFRESH).status_code == 200
