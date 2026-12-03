"""Which events are audited, by whom, and that failures and secrets leave no trace (P1-05)."""

import json
from collections.abc import Callable
from datetime import datetime, timedelta

import pytest
from fastapi import FastAPI
from fastapi.routing import iter_route_contexts
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import audit
from app.core.audit import AuditAction, AuditLog
from app.core.db import DbSession
from app.core.errors import Conflict
from app.core.permissions import Role
from app.modules.users.models import User
from tests.auth.helpers import CHANGE_PASSWORD, LOGOUT, ME, bearer, login
from tests.conftest import DEFAULT_TEST_NOW
from tests.factories import DEFAULT_PASSWORD, make_user

USERS = "/api/v1/users"


def records(db: Session) -> list[AuditLog]:
    return list(db.scalars(select(AuditLog).order_by(AuditLog.id)))


def only(db: Session, action: AuditAction) -> AuditLog:
    matching = [r for r in records(db) if r.action == action]
    assert len(matching) == 1, [(r.action, r.summary) for r in records(db)]
    return matching[0]


@pytest.fixture
def admin(db_session: Session) -> User:
    return make_user(db_session, username="boss", roles=[Role.ADMIN])


@pytest.fixture
def as_admin(client: TestClient, admin: User) -> dict[str, str]:
    headers = bearer(login(client, "boss").json()["access_token"])
    return headers


# --- sign-in events ---------------------------------------------------------------------------


def test_successful_sign_in_is_one_login_record(client: TestClient, db_session: Session) -> None:
    user = make_user(db_session, username="zahra")

    login(client, "zahra")

    entry = only(db_session, AuditAction.LOGIN)
    assert (entry.user_id, entry.entity_type, entry.entity_id) == (user.id, "user", user.id)
    assert entry.summary == "Signed in"
    assert entry.ip_address == "testclient"
    assert len(records(db_session)) == 1


def test_wrong_password_is_one_failed_record_for_that_account(
    client: TestClient, db_session: Session
) -> None:
    user = make_user(db_session, username="zahra")

    login(client, "zahra", "wrong-password")

    entry = only(db_session, AuditAction.LOGIN_FAILED)
    assert entry.user_id == user.id
    assert entry.summary == "Wrong password (1 of 5)"
    assert len(records(db_session)) == 1


def test_unknown_username_is_recorded_without_an_actor(
    client: TestClient, db_session: Session
) -> None:
    login(client, "ghost", "whatever")

    entry = only(db_session, AuditAction.LOGIN_FAILED)
    assert entry.user_id is None
    assert entry.summary == "Failed sign-in for unknown username 'ghost'"


def test_lockout_and_locked_attempts_are_recorded(client: TestClient, db_session: Session) -> None:
    make_user(db_session, username="zahra")

    for _ in range(6):
        login(client, "zahra", "wrong-password")

    summaries = [r.summary for r in records(db_session)]
    assert summaries == [
        "Wrong password (1 of 5)",
        "Wrong password (2 of 5)",
        "Wrong password (3 of 5)",
        "Wrong password (4 of 5)",
        "Wrong password; account locked for 15 minutes",
        "Sign-in refused: account is locked",
    ]


def test_deactivated_account_sign_in_is_recorded(client: TestClient, db_session: Session) -> None:
    make_user(db_session, username="gone", is_active=False)

    login(client, "gone")

    assert only(db_session, AuditAction.LOGIN_FAILED).summary == (
        "Sign-in refused: account is deactivated"
    )


def test_sign_out_is_one_logout_record(client: TestClient, db_session: Session) -> None:
    user = make_user(db_session, username="zahra")
    headers = bearer(login(client, "zahra").json()["access_token"])

    client.post(LOGOUT, headers=headers)

    entry = only(db_session, AuditAction.LOGOUT)
    assert entry.user_id == user.id


def test_password_change_is_one_record(client: TestClient, db_session: Session) -> None:
    user = make_user(db_session, username="zahra", must_change_password=True)
    headers = bearer(login(client, "zahra").json()["access_token"])

    client.post(
        CHANGE_PASSWORD,
        headers=headers,
        json={"current_password": DEFAULT_PASSWORD, "new_password": "brand-new-password"},
    )

    entry = only(db_session, AuditAction.PASSWORD_CHANGE)
    assert entry.user_id == user.id
    assert entry.changes == {"must_change_password": [True, False]}


def test_profile_update_records_the_difference_and_a_no_op_records_nothing(
    client: TestClient, db_session: Session
) -> None:
    make_user(db_session, username="zahra", full_name="Zahra")
    headers = bearer(login(client, "zahra").json()["access_token"])

    client.patch(
        ME, headers=headers, json={"full_name": "Zahra Ahmadi", "preferred_language": "fa"}
    )
    client.patch(ME, headers=headers, json={"full_name": "Zahra Ahmadi"})

    entry = only(db_session, AuditAction.UPDATE)
    assert entry.changes == {
        "full_name": ["Zahra", "Zahra Ahmadi"],
        "preferred_language": [None, "fa"],
    }


# --- user management (P1-04) ------------------------------------------------------------------


def test_user_creation_is_one_record_by_the_admin(
    client: TestClient, as_admin: dict[str, str], admin: User, db_session: Session
) -> None:
    body = client.post(
        USERS,
        headers=as_admin,
        json={"username": "karim", "full_name": "Karim", "roles": ["teacher", "registrar"]},
    ).json()

    entry = only(db_session, AuditAction.CREATE)
    assert (entry.user_id, entry.entity_id) == (admin.id, body["user"]["id"])
    assert entry.summary == "Created user 'karim' (registrar, teacher)"
    assert entry.changes is not None
    assert entry.changes["roles"] == [None, ["registrar", "teacher"]]
    assert entry.changes["must_change_password"] == [None, True]
    assert body["temporary_password"] not in json.dumps(entry.changes)


def test_user_update_records_only_changed_fields(
    client: TestClient, as_admin: dict[str, str], admin: User, db_session: Session
) -> None:
    user = make_user(db_session, username="karim", full_name="Karim", roles=[Role.TEACHER])

    client.patch(
        f"{USERS}/{user.id}",
        headers=as_admin,
        json={"full_name": "Karim", "roles": ["teacher", "accountant"]},
    )
    client.patch(f"{USERS}/{user.id}", headers=as_admin, json={"full_name": "Karim"})

    entry = only(db_session, AuditAction.UPDATE)
    assert entry.user_id == admin.id
    assert entry.changes == {"roles": [["teacher"], ["accountant", "teacher"]]}


def test_activation_changes_are_recorded_once_each(
    client: TestClient, as_admin: dict[str, str], db_session: Session
) -> None:
    user = make_user(db_session, username="karim")

    for path in ("deactivate", "deactivate", "activate", "activate"):
        client.post(f"{USERS}/{user.id}/{path}", headers=as_admin)

    updates = [r for r in records(db_session) if r.action == AuditAction.UPDATE]
    assert [(r.summary, r.changes) for r in updates] == [
        ("Deactivated user 'karim'", {"is_active": [True, False]}),
        ("Activated user 'karim'", {"is_active": [False, True]}),
    ]


def test_password_reset_is_one_record_by_the_admin(
    client: TestClient, as_admin: dict[str, str], admin: User, db_session: Session
) -> None:
    user = make_user(db_session, username="karim")

    temporary = client.post(f"{USERS}/{user.id}/reset-password", headers=as_admin).json()[
        "temporary_password"
    ]

    entry = only(db_session, AuditAction.PASSWORD_CHANGE)
    assert (entry.user_id, entry.entity_id) == (admin.id, user.id)
    assert entry.changes == {"must_change_password": [False, True]}
    assert temporary not in entry.summary


# --- failed requests leave nothing ------------------------------------------------------------


def _non_login_records(db: Session) -> list[AuditLog]:
    return [r for r in records(db) if r.action not in {AuditAction.LOGIN}]


@pytest.mark.parametrize(
    "request_failing",
    [
        lambda c, h, a: c.post(USERS, headers=h, json={"username": "boss", "full_name": "x",
                                                         "roles": ["admin"]}),
        lambda c, h, a: c.patch(f"{USERS}/{a.id}", headers=h, json={"roles": ["teacher"]}),
        lambda c, h, a: c.post(f"{USERS}/{a.id}/deactivate", headers=h),
        lambda c, h, a: c.post(CHANGE_PASSWORD, headers=h,
                               json={"current_password": "wrong", "new_password": "whatever-new"}),
    ],
    ids=["duplicate user", "last admin demotion", "self deactivation", "wrong current password"],
)  # fmt: skip
def test_rejected_requests_leave_no_record(
    client: TestClient,
    as_admin: dict[str, str],
    admin: User,
    db_session: Session,
    request_failing: Callable[..., object],
) -> None:
    response = request_failing(client, as_admin, admin)

    assert getattr(response, "status_code") >= 400  # noqa: B009
    assert _non_login_records(db_session) == []


@pytest.fixture
def app(app: FastAPI) -> FastAPI:
    @app.post("/api/v1/test/record-then-fail")
    def record_then_fail(db: DbSession) -> None:
        audit.record(db, None, AuditAction.UPDATE, "test", 1, "Should be rolled back")
        raise Conflict("Something else went wrong.", code="test_conflict")

    return app


def test_a_record_written_before_a_failure_is_rolled_back(
    client: TestClient, db_session: Session
) -> None:
    assert client.post("/api/v1/test/record-then-fail").status_code == 409

    assert records(db_session) == []


# --- secrets ----------------------------------------------------------------------------------


def test_no_password_hash_or_token_appears_in_any_record(
    client: TestClient, as_admin: dict[str, str], db_session: Session
) -> None:
    secrets: set[str] = {DEFAULT_PASSWORD, "brand-new-password", "typed-wrong-password"}
    created = client.post(
        USERS, headers=as_admin, json={"username": "karim", "full_name": "K", "roles": ["teacher"]}
    ).json()
    secrets.add(created["temporary_password"])
    user_id = created["user"]["id"]
    reset = client.post(f"{USERS}/{user_id}/reset-password", headers=as_admin).json()
    secrets.add(reset["temporary_password"])

    login(client, "karim", "typed-wrong-password")
    signed_in = login(client, "karim", reset["temporary_password"])
    secrets |= {signed_in.json()["access_token"], signed_in.cookies["refresh_token"]}
    changed = client.post(
        CHANGE_PASSWORD,
        headers=bearer(signed_in.json()["access_token"]),
        json={
            "current_password": reset["temporary_password"],
            "new_password": "brand-new-password",
        },
    )
    secrets |= {changed.json()["access_token"], changed.cookies["refresh_token"]}
    client.post(LOGOUT, headers=bearer(changed.json()["access_token"]))

    stored_hashes = {u.password_hash for u in db_session.scalars(select(User))}
    serialized = json.dumps(
        [{"summary": r.summary, "changes": r.changes} for r in records(db_session)],
        ensure_ascii=False,
    )
    assert [r.action.value for r in records(db_session)] == [
        "login",  # the admin, in the fixture
        "create",
        "password_change",  # reset by the admin
        "login_failed",
        "login",
        "password_change",
        "logout",
    ]
    for value in secrets | stored_hashes | {"$argon2", "password_hash"}:
        assert value not in serialized


def test_diff_and_record_drop_secret_fields_at_any_depth() -> None:
    changes = audit.diff(
        {"name": "a", "password_hash": "h1", "nested": {"token": "t", "ok": 1}},
        {"name": "b", "password_hash": "h2", "nested": {"token": "u", "ok": 2}},
    )

    assert changes == {"name": ["a", "b"], "nested": [{"ok": 1}, {"ok": 2}]}


@pytest.mark.parametrize(
    ("name", "secret"),
    [
        ("password", True),
        ("password_hash", True),
        ("new_password", True),
        ("temporary_password", True),
        ("refresh_token", True),
        ("token_hash", True),
        ("SECRET_KEY", True),
        ("must_change_password", False),
        ("full_name", False),
        ("failed_login_count", False),
    ],
)
def test_which_fields_count_as_secret(name: str, secret: bool) -> None:
    assert audit.is_secret_field(name) is secret


def test_diff_makes_values_json_friendly() -> None:
    when = datetime(2026, 3, 21, 3, 30, tzinfo=DEFAULT_TEST_NOW.tzinfo)

    changes = audit.diff(
        {"roles": {Role.TEACHER}, "at": None, "same": 1},
        {"roles": {Role.ADMIN, Role.TEACHER}, "at": when, "same": 1},
    )

    assert changes == {
        "roles": [["teacher"], ["admin", "teacher"]],
        "at": [None, "2026-03-21T03:30:00+00:00"],
    }


def test_summary_is_cut_to_the_column_length(db_session: Session) -> None:
    entry = audit.record(db_session, None, AuditAction.UPDATE, "test", None, "x" * 600)

    assert len(entry.summary) == 500


def test_records_use_the_application_clock(
    db_session: Session, frozen_clock: Callable[[datetime], None]
) -> None:
    frozen_clock(DEFAULT_TEST_NOW + timedelta(hours=2))

    entry = audit.record(db_session, None, AuditAction.UPDATE, "test", None, "x")

    assert entry.created_at == DEFAULT_TEST_NOW + timedelta(hours=2)


# --- append-only ------------------------------------------------------------------------------


def test_there_is_no_route_that_changes_or_deletes_audit_records(app: FastAPI) -> None:
    audit_routes = [r for r in iter_route_contexts(app.routes) if "audit" in r.path]

    assert audit_routes, "the audit-logs route should exist"
    for route in audit_routes:
        assert route.methods <= {"GET", "HEAD"}, (route.path, route.methods)
