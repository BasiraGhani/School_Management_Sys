"""/users endpoints (P1-04). Each endpoint: success, validation failure, forbidden, not found."""

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import AuditLog
from app.core.errors import Conflict
from app.core.permissions import Role
from app.core.security import verify_password
from app.modules.users.models import User
from app.modules.users.service import set_active
from tests.auth.helpers import REFRESH, bearer, error_code, login, use_refresh_token
from tests.factories import make_user

USERS = "/api/v1/users"


@pytest.fixture
def admin(db_session: Session) -> User:
    return make_user(db_session, username="boss", full_name="Head Admin", roles=[Role.ADMIN])


@pytest.fixture
def as_admin(client: TestClient, admin: User) -> dict[str, str]:
    return bearer(login(client, "boss").json()["access_token"])


@pytest.fixture
def as_registrar(client: TestClient, db_session: Session) -> dict[str, str]:
    make_user(db_session, username="office", roles=[Role.REGISTRAR])
    return bearer(login(client, "office").json()["access_token"])


def no_secrets(response: Response) -> Response:
    assert "password_hash" not in response.text
    assert "$argon2" not in response.text
    return response


# --- permissions: every endpoint needs users:manage ------------------------------------------

ENDPOINTS = [
    ("GET", USERS, None),
    ("POST", USERS, {"username": "x-user", "full_name": "X", "roles": ["teacher"]}),
    ("GET", f"{USERS}/1", None),
    ("PATCH", f"{USERS}/1", {"full_name": "X"}),
    ("POST", f"{USERS}/1/activate", None),
    ("POST", f"{USERS}/1/deactivate", None),
    ("POST", f"{USERS}/1/reset-password", None),
]


@pytest.mark.parametrize(("method", "path", "body"), ENDPOINTS)
def test_every_endpoint_is_forbidden_without_users_manage(
    client: TestClient, as_registrar: dict[str, str], method: str, path: str, body: object
) -> None:
    response = client.request(method, path, headers=as_registrar, json=body)

    assert response.status_code == 403
    assert error_code(response) == "forbidden"


@pytest.mark.parametrize(("method", "path", "body"), ENDPOINTS)
def test_every_endpoint_needs_a_signed_in_user(
    client: TestClient, method: str, path: str, body: object
) -> None:
    assert client.request(method, path, json=body).status_code == 401


@pytest.mark.parametrize(
    ("method", "suffix", "body"),
    [
        ("GET", "", None),
        ("PATCH", "", {"full_name": "X"}),
        ("POST", "/activate", None),
        ("POST", "/deactivate", None),
        ("POST", "/reset-password", None),
    ],
)
def test_unknown_user_is_404(
    client: TestClient, as_admin: dict[str, str], method: str, suffix: str, body: object
) -> None:
    response = client.request(method, f"{USERS}/99999{suffix}", headers=as_admin, json=body)

    assert response.status_code == 404
    assert error_code(response) == "not_found"


def test_non_numeric_or_zero_id_is_a_validation_error(
    client: TestClient, as_admin: dict[str, str]
) -> None:
    assert client.get(f"{USERS}/abc", headers=as_admin).status_code == 422
    assert client.get(f"{USERS}/0", headers=as_admin).status_code == 422


def test_there_is_no_delete_endpoint(
    client: TestClient, as_admin: dict[str, str], admin: User
) -> None:
    assert client.delete(f"{USERS}/{admin.id}", headers=as_admin).status_code == 405


# --- create -----------------------------------------------------------------------------------


def test_create_returns_the_user_and_a_one_time_temporary_password(
    client: TestClient, as_admin: dict[str, str], db_session: Session
) -> None:
    response = no_secrets(
        client.post(
            USERS,
            headers=as_admin,
            json={
                "username": "Zahra.Ahmadi",
                "full_name": "زهرا احمدی",
                "email": "zahra@school.af",
                "phone": "0799123456",
                "roles": ["registrar", "teacher", "teacher"],
                "preferred_language": "fa",
            },
        )
    )

    assert response.status_code == 201
    body = response.json()
    user = body["user"]
    assert user["username"] == "zahra.ahmadi"
    assert user["roles"] == ["registrar", "teacher"]
    assert user["must_change_password"] is True
    assert user["is_active"] is True
    temporary = body["temporary_password"]
    assert len(temporary) >= 12

    stored = db_session.get(User, user["id"])
    assert stored is not None and verify_password(temporary, stored.password_hash)
    assert (
        "temporary_password"
        not in no_secrets(client.get(f"{USERS}/{user['id']}", headers=as_admin)).text
    )


def test_new_user_must_change_the_temporary_password(
    client: TestClient, as_admin: dict[str, str]
) -> None:
    created = client.post(
        USERS, headers=as_admin, json={"username": "newbie", "full_name": "N", "roles": ["teacher"]}
    ).json()

    signed_in = login(client, "newbie", created["temporary_password"])

    assert signed_in.status_code == 200
    assert signed_in.json()["user"]["must_change_password"] is True


def test_duplicate_username_in_any_case_is_409(
    client: TestClient, as_admin: dict[str, str]
) -> None:
    response = client.post(
        USERS, headers=as_admin, json={"username": "BOSS", "full_name": "Again", "roles": ["admin"]}
    )

    assert response.status_code == 409
    assert error_code(response) == "duplicate"


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"full_name": "N", "roles": ["teacher"]}, "username"),
        ({"username": "ab", "full_name": "N", "roles": ["teacher"]}, "username"),
        ({"username": "has space", "full_name": "N", "roles": ["teacher"]}, "username"),
        ({"username": "علی", "full_name": "N", "roles": ["teacher"]}, "username"),
        ({"username": "okname", "full_name": "  ", "roles": ["teacher"]}, "full_name"),
        ({"username": "okname", "full_name": "N", "roles": []}, "roles"),
        ({"username": "okname", "full_name": "N", "roles": ["janitor"]}, "roles.0"),
        ({"username": "okname", "full_name": "N", "roles": ["teacher"], "email": "no-at"}, "email"),
        (
            {"username": "okname", "full_name": "N", "roles": ["teacher"], "password": "x"},
            "password",
        ),
    ],
)
def test_create_validation_errors(
    client: TestClient, as_admin: dict[str, str], body: dict[str, object], field: str
) -> None:
    response = client.post(USERS, headers=as_admin, json=body)

    assert response.status_code == 422
    assert field in {f["field"] for f in response.json()["error"]["details"]["fields"]}


# --- list -------------------------------------------------------------------------------------


@pytest.fixture
def directory(db_session: Session, admin: User) -> None:
    make_user(db_session, username="ahmad", full_name="Ahmad Karimi", roles=[Role.TEACHER])
    make_user(db_session, username="zarghuna", full_name="Zarghuna Noori", roles=[Role.ACCOUNTANT])
    make_user(db_session, username="karim", full_name="Karim 50% Off", roles=[Role.TEACHER],
              is_active=False)  # fmt: skip
    make_user(db_session, username="mixed", roles=[Role.REGISTRAR, Role.TEACHER])


def usernames(response: Response) -> list[str]:
    return [u["username"] for u in no_secrets(response).json()["items"]]


@pytest.mark.usefixtures("directory")
def test_list_is_paginated_and_sorted_by_username(
    client: TestClient, as_admin: dict[str, str]
) -> None:
    body = client.get(USERS, headers=as_admin, params={"page_size": 2}).json()

    assert (body["total"], body["page"], body["page_size"]) == (5, 1, 2)
    assert [u["username"] for u in body["items"]] == ["ahmad", "boss"]


@pytest.mark.usefixtures("directory")
def test_list_search_filters_and_sort(client: TestClient, as_admin: dict[str, str]) -> None:
    def get(**params: object) -> list[str]:
        return usernames(client.get(USERS, headers=as_admin, params=params))

    assert get(q="KARIM") == ["ahmad", "karim"]  # name or username, any case
    assert get(q="50%") == ["karim"]  # % is literal, not a wildcard
    assert get(q="_") == []
    assert get(role="teacher") == ["ahmad", "karim", "mixed"]
    assert get(role="teacher", is_active="true") == ["ahmad", "mixed"]
    assert get(is_active="false") == ["karim"]
    assert get(sort="-username")[:2] == ["zarghuna", "mixed"]
    assert get(sort="full_name")[0] == "ahmad"


@pytest.mark.parametrize(
    ("params", "field"),
    [
        ({"sort": "password_hash"}, "sort"),
        ({"role": "janitor"}, "role"),
        ({"is_active": "maybe"}, "is_active"),
        ({"page_size": 101}, "page_size"),
        ({"q": "x" * 101}, "q"),
    ],
)
def test_list_validation_errors(
    client: TestClient, as_admin: dict[str, str], params: dict[str, object], field: str
) -> None:
    response = client.get(USERS, headers=as_admin, params=params)

    assert response.status_code == 422
    assert field in {f["field"] for f in response.json()["error"]["details"]["fields"]}


# --- read and update --------------------------------------------------------------------------


def test_read_user(client: TestClient, as_admin: dict[str, str], admin: User) -> None:
    body = no_secrets(client.get(f"{USERS}/{admin.id}", headers=as_admin)).json()

    assert (body["id"], body["username"], body["roles"]) == (admin.id, "boss", ["admin"])


def test_update_name_email_phone_and_roles(
    client: TestClient, as_admin: dict[str, str], db_session: Session
) -> None:
    user = make_user(db_session, username="karim", roles=[Role.TEACHER, Role.REGISTRAR])

    response = client.patch(
        f"{USERS}/{user.id}",
        headers=as_admin,
        json={"full_name": "Karim Rahimi", "email": "k@school.af", "phone": "0700",
              "roles": ["registrar", "accountant"]},
    )  # fmt: skip

    body = no_secrets(response).json()
    assert response.status_code == 200
    assert (body["full_name"], body["email"], body["phone"]) == (
        "Karim Rahimi",
        "k@school.af",
        "0700",
    )
    assert body["roles"] == ["accountant", "registrar"]

    cleared = client.patch(f"{USERS}/{user.id}", headers=as_admin, json={"email": None}).json()
    assert cleared["email"] is None
    assert cleared["full_name"] == "Karim Rahimi"


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"full_name": None}, "full_name"),
        ({"full_name": ""}, "full_name"),
        ({"roles": []}, "roles"),
        ({"roles": None}, "roles"),
        ({"email": "bad"}, "email"),
        ({"username": "rename"}, "username"),
        ({"is_active": False}, "is_active"),
    ],
)
def test_update_validation_errors(
    client: TestClient, as_admin: dict[str, str], admin: User, body: dict[str, object], field: str
) -> None:
    response = client.patch(f"{USERS}/{admin.id}", headers=as_admin, json=body)

    assert response.status_code == 422
    assert field in {f["field"] for f in response.json()["error"]["details"]["fields"]}


def test_the_last_active_admin_cannot_lose_the_admin_role(
    client: TestClient, as_admin: dict[str, str], admin: User
) -> None:
    response = client.patch(f"{USERS}/{admin.id}", headers=as_admin, json={"roles": ["registrar"]})

    assert response.status_code == 409
    assert error_code(response) == "last_admin"


def test_an_admin_can_be_demoted_while_another_active_admin_remains(
    client: TestClient, as_admin: dict[str, str], db_session: Session
) -> None:
    second = make_user(db_session, username="deputy", roles=[Role.ADMIN])

    response = client.patch(f"{USERS}/{second.id}", headers=as_admin, json={"roles": ["registrar"]})

    assert response.status_code == 200
    assert response.json()["roles"] == ["registrar"]


def test_an_inactive_admin_does_not_count_as_another_admin(
    client: TestClient, as_admin: dict[str, str], admin: User, db_session: Session
) -> None:
    make_user(db_session, username="retired", roles=[Role.ADMIN], is_active=False)

    response = client.patch(f"{USERS}/{admin.id}", headers=as_admin, json={"roles": ["teacher"]})

    assert error_code(response) == "last_admin"


# --- activate / deactivate --------------------------------------------------------------------


def test_deactivate_ends_sessions_and_refuses_existing_access(
    client: TestClient, as_admin: dict[str, str], db_session: Session
) -> None:
    user = make_user(db_session, username="leaving", roles=[Role.TEACHER])
    signed_in = login(client, "leaving")
    their_access = bearer(signed_in.json()["access_token"])
    their_refresh = signed_in.cookies.get("refresh_token")
    assert client.get("/api/v1/auth/me", headers=their_access).status_code == 200

    response = client.post(f"{USERS}/{user.id}/deactivate", headers=as_admin)

    assert response.status_code == 200
    assert response.json()["is_active"] is False
    assert client.get("/api/v1/auth/me", headers=their_access).status_code == 401
    use_refresh_token(client, their_refresh)
    assert client.post(REFRESH).status_code == 401
    assert login(client, "leaving").status_code == 401


def test_activate_lets_the_user_sign_in_again(
    client: TestClient, as_admin: dict[str, str], db_session: Session
) -> None:
    user = make_user(db_session, username="back", is_active=False)

    response = client.post(f"{USERS}/{user.id}/activate", headers=as_admin)

    assert response.json()["is_active"] is True
    assert login(client, "back").status_code == 200


def test_activate_and_deactivate_are_idempotent(
    client: TestClient, as_admin: dict[str, str], db_session: Session
) -> None:
    user = make_user(db_session, username="twice")

    for _ in range(2):
        assert client.post(f"{USERS}/{user.id}/deactivate", headers=as_admin).status_code == 200
    for _ in range(2):
        assert client.post(f"{USERS}/{user.id}/activate", headers=as_admin).status_code == 200


def test_a_user_cannot_deactivate_themself(
    client: TestClient, as_admin: dict[str, str], admin: User
) -> None:
    response = client.post(f"{USERS}/{admin.id}/deactivate", headers=as_admin)

    assert response.status_code == 409
    assert error_code(response) == "cannot_deactivate_self"


# --- unlock -------------------------------------------------------------------------------------


def locked_user(client: TestClient, db_session: Session) -> User:
    """A teacher locked out by five wrong passwords."""
    user = make_user(db_session, username="forgetful", roles=[Role.TEACHER])
    for _ in range(5):
        login(client, "forgetful", "wrong-password")
    assert error_code(login(client, "forgetful")) == "account_locked"
    return user


def test_an_admin_unlocks_a_locked_account(
    client: TestClient, as_admin: dict[str, str], db_session: Session
) -> None:
    user = locked_user(client, db_session)
    listed = client.get(f"{USERS}?q=forgetful", headers=as_admin).json()["items"][0]
    assert listed["locked_until"] is not None

    response = client.post(f"{USERS}/{user.id}/unlock", headers=as_admin)

    assert response.status_code == 200
    assert response.json()["locked_until"] is None
    assert login(client, "forgetful").status_code == 200
    entries = [
        a.summary
        for a in db_session.scalars(
            select(AuditLog).where(AuditLog.entity_type == "user", AuditLog.entity_id == user.id)
        )
    ]
    assert "Unlocked the sign-in of 'forgetful'" in entries


def test_unlocking_an_account_that_is_not_locked_changes_nothing(
    client: TestClient, as_admin: dict[str, str], db_session: Session
) -> None:
    user = make_user(db_session, username="fine")

    response = client.post(f"{USERS}/{user.id}/unlock", headers=as_admin)

    assert response.status_code == 200
    audited = db_session.scalars(
        select(AuditLog).where(AuditLog.entity_type == "user", AuditLog.entity_id == user.id)
    ).all()
    assert [a.summary for a in audited if "Unlocked" in a.summary] == []


def test_only_user_managers_unlock(
    client: TestClient, as_registrar: dict[str, str], db_session: Session
) -> None:
    user = locked_user(client, db_session)

    response = client.post(f"{USERS}/{user.id}/unlock", headers=as_registrar)

    assert (response.status_code, error_code(response)) == (403, "forbidden")
    assert client.post(f"{USERS}/{user.id}/unlock").status_code == 401


@pytest.mark.parametrize(
    ("user_id", "status", "code"), [(9999, 404, "not_found"), (0, 422, "validation_error")]
)
def test_unlock_refuses_unknown_or_bad_ids(
    client: TestClient, as_admin: dict[str, str], user_id: int, status: int, code: str
) -> None:
    response = client.post(f"{USERS}/{user_id}/unlock", headers=as_admin)

    assert (response.status_code, error_code(response)) == (status, code)


def test_another_admin_can_be_deactivated(
    client: TestClient, as_admin: dict[str, str], db_session: Session
) -> None:
    second = make_user(db_session, username="deputy", roles=[Role.ADMIN])

    assert client.post(f"{USERS}/{second.id}/deactivate", headers=as_admin).status_code == 200


def test_the_last_active_admin_cannot_be_deactivated(db_session: Session) -> None:
    # Through the API the only admin is always the caller (self rule); check the rule directly.
    only_admin = make_user(db_session, username="sole", roles=[Role.ADMIN])
    someone_else = make_user(db_session, username="other", roles=[Role.REGISTRAR])

    with pytest.raises(Conflict) as excinfo:
        set_active(db_session, actor=someone_else, user=only_admin, active=False)

    assert excinfo.value.code == "last_admin"
    assert only_admin.is_active is True


# --- reset password ---------------------------------------------------------------------------


def test_reset_password_sets_a_temporary_one_and_ends_sessions(
    client: TestClient, as_admin: dict[str, str], db_session: Session
) -> None:
    user = make_user(db_session, username="forgetful", roles=[Role.TEACHER])
    old_refresh = login(client, "forgetful").cookies.get("refresh_token")
    user.failed_login_count, user.locked_until = 3, None

    response = no_secrets(client.post(f"{USERS}/{user.id}/reset-password", headers=as_admin))

    assert response.status_code == 200
    temporary = response.json()["temporary_password"]
    assert login(client, "forgetful").status_code == 401  # old password gone
    fresh = login(client, "forgetful", temporary)
    assert fresh.status_code == 200
    assert fresh.json()["user"]["must_change_password"] is True
    use_refresh_token(client, old_refresh)
    assert client.post(REFRESH).status_code == 401


def test_reset_password_unlocks_a_locked_account(
    client: TestClient, as_admin: dict[str, str], db_session: Session
) -> None:
    user = make_user(db_session, username="locked")
    for _ in range(5):
        login(client, "locked", "wrong-password")
    assert error_code(login(client, "locked")) == "account_locked"

    temporary = client.post(f"{USERS}/{user.id}/reset-password", headers=as_admin).json()[
        "temporary_password"
    ]

    assert login(client, "locked", temporary).status_code == 200
