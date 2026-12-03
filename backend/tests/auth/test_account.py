"""/auth/me, change-password and the must-change-password gate."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.permissions import ROLE_PERMISSIONS, Role
from app.core.security import verify_password
from app.modules.auth.dependencies import CurrentUser
from tests.auth.helpers import (
    CHANGE_PASSWORD,
    LOGOUT,
    ME,
    REFRESH,
    bearer,
    error_code,
    login,
    refresh_token_of,
    use_refresh_token,
)
from tests.factories import DEFAULT_PASSWORD, make_user

NEW_PASSWORD = "a-brand-new-password"


def signed_in(client: TestClient, username: str) -> dict[str, str]:
    return bearer(login(client, username).json()["access_token"])


# --- /auth/me ---------------------------------------------------------------------------------


def test_me_returns_user_roles_and_permissions(client: TestClient, db_session: Session) -> None:
    user = make_user(db_session, username="zahra", full_name="Zahra Ahmadi")

    body = client.get(ME, headers=signed_in(client, "zahra")).json()

    assert body["id"] == user.id
    assert body["username"] == "zahra"
    assert body["full_name"] == "Zahra Ahmadi"
    assert body["roles"] == ["registrar"]
    assert body["permissions"] == sorted(p.value for p in ROLE_PERMISSIONS[Role.REGISTRAR])
    assert body["must_change_password"] is False
    assert "password_hash" not in body


def test_me_needs_a_signed_in_user(client: TestClient) -> None:
    assert client.get(ME).status_code == 401
    assert client.patch(ME, json={"phone": "0700"}).status_code == 401


def test_patch_me_updates_name_phone_and_language(client: TestClient, db_session: Session) -> None:
    make_user(db_session, username="zahra")
    headers = signed_in(client, "zahra")

    response = client.patch(
        ME,
        headers=headers,
        json={"full_name": " زهرا احمدی ", "phone": "0799 123 456", "preferred_language": "fa"},
    )

    assert response.status_code == 200
    body = response.json()
    assert (body["full_name"], body["phone"], body["preferred_language"]) == (
        "زهرا احمدی",
        "0799 123 456",
        "fa",
    )
    assert client.get(ME, headers=headers).json()["preferred_language"] == "fa"


def test_patch_me_leaves_omitted_fields_alone_and_clears_an_empty_phone(
    client: TestClient, db_session: Session
) -> None:
    user = make_user(db_session, username="zahra", full_name="Zahra")
    user.phone = "0700"
    headers = signed_in(client, "zahra")

    body = client.patch(ME, headers=headers, json={"phone": ""}).json()

    assert body["full_name"] == "Zahra"
    assert body["phone"] is None


@pytest.mark.parametrize(
    ("payload", "field"),
    [
        ({"full_name": ""}, "full_name"),
        ({"full_name": None}, "full_name"),
        ({"full_name": "x" * 151}, "full_name"),
        ({"preferred_language": "de"}, "preferred_language"),
        ({"username": "someone-else"}, "username"),
        ({"phone": "0" * 31}, "phone"),
    ],
)
def test_patch_me_rejects_invalid_or_forbidden_fields(
    client: TestClient, db_session: Session, payload: dict[str, object], field: str
) -> None:
    make_user(db_session, username="zahra")

    response = client.patch(ME, headers=signed_in(client, "zahra"), json=payload)

    assert response.status_code == 422
    assert error_code(response) == "validation_error"
    assert field in {f["field"] for f in response.json()["error"]["details"]["fields"]}


# --- change password --------------------------------------------------------------------------


def test_change_password_requires_the_current_password(
    client: TestClient, db_session: Session
) -> None:
    user = make_user(db_session, username="zahra")

    response = client.post(
        CHANGE_PASSWORD,
        headers=signed_in(client, "zahra"),
        json={"current_password": "wrong-one", "new_password": NEW_PASSWORD},
    )

    assert response.status_code == 422
    assert response.json()["error"]["details"]["fields"] == [
        {"field": "current_password", "code": "incorrect"}
    ]
    db_session.refresh(user)
    assert verify_password(DEFAULT_PASSWORD, user.password_hash)


@pytest.mark.parametrize(
    ("new_password", "codes"),
    [
        ("short", ["password_too_short"]),
        ("Zahra.Long", []),  # sanity: a fine password passes
        ("ZAHRA-USER", ["password_same_as_username"]),
    ],
)
def test_change_password_enforces_the_policy(
    client: TestClient, db_session: Session, new_password: str, codes: list[str]
) -> None:
    make_user(db_session, username="zahra-user")

    response = client.post(
        CHANGE_PASSWORD,
        headers=signed_in(client, "zahra-user"),
        json={"current_password": DEFAULT_PASSWORD, "new_password": new_password},
    )

    if codes:
        assert response.status_code == 422
        assert [f["code"] for f in response.json()["error"]["details"]["fields"]] == codes
    else:
        assert response.status_code == 200


def test_change_password_clears_the_flag_and_ends_other_sessions(
    client: TestClient, db_session: Session
) -> None:
    make_user(db_session, username="zahra", must_change_password=True)
    other_session = refresh_token_of(login(client, "zahra"))
    this_login = login(client, "zahra")

    response = client.post(
        CHANGE_PASSWORD,
        headers=bearer(this_login.json()["access_token"]),
        json={"current_password": DEFAULT_PASSWORD, "new_password": NEW_PASSWORD},
    )

    assert response.status_code == 200
    assert response.json()["user"]["must_change_password"] is False
    new_session = refresh_token_of(response)

    use_refresh_token(client, other_session)
    assert client.post(REFRESH).status_code == 401
    use_refresh_token(client, refresh_token_of(this_login))
    assert client.post(REFRESH).status_code == 401
    use_refresh_token(client, new_session)
    assert client.post(REFRESH).status_code == 200

    assert login(client, "zahra").status_code == 401
    assert login(client, "zahra", NEW_PASSWORD).status_code == 200


# --- must-change-password gate (ARCHITECTURE.md §4.1) ----------------------------------------


@pytest.fixture
def app(app: FastAPI) -> FastAPI:
    @app.get("/api/v1/test/protected")
    def protected(user: CurrentUser) -> dict[str, str]:
        return {"user": user.username}

    return app


def test_user_who_must_change_password_reaches_only_the_allowed_endpoints(
    client: TestClient, db_session: Session
) -> None:
    make_user(db_session, username="newbie", must_change_password=True)
    signed = login(client, "newbie")
    assert signed.status_code == 200
    assert signed.json()["user"]["must_change_password"] is True
    headers = bearer(signed.json()["access_token"])

    blocked = client.get("/api/v1/test/protected", headers=headers)
    assert blocked.status_code == 403
    assert error_code(blocked) == "password_change_required"

    assert client.get(ME, headers=headers).status_code == 200
    assert client.patch(ME, headers=headers, json={"preferred_language": "ps"}).status_code == 200

    changed = client.post(
        CHANGE_PASSWORD,
        headers=headers,
        json={"current_password": DEFAULT_PASSWORD, "new_password": NEW_PASSWORD},
    )
    assert changed.status_code == 200

    fresh = bearer(changed.json()["access_token"])
    assert client.get("/api/v1/test/protected", headers=fresh).json() == {"user": "newbie"}
    assert client.post(LOGOUT, headers=fresh).status_code == 204


def test_logout_is_allowed_before_changing_the_password(
    client: TestClient, db_session: Session
) -> None:
    make_user(db_session, username="newbie", must_change_password=True)

    assert client.post(LOGOUT, headers=signed_in(client, "newbie")).status_code == 204


def test_signed_in_user_without_pending_change_passes_the_gate(
    client: TestClient, db_session: Session
) -> None:
    make_user(db_session, username="zahra")

    response = client.get("/api/v1/test/protected", headers=signed_in(client, "zahra"))

    assert response.json() == {"user": "zahra"}
