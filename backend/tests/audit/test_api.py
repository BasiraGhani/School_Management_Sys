"""GET /audit-logs (FR-AUD-2)."""

from collections.abc import Callable
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core import audit
from app.core.audit import AuditAction
from app.core.permissions import Role
from app.modules.users.models import User
from tests.auth.helpers import bearer, error_code, login
from tests.factories import make_user

AUDIT = "/api/v1/audit-logs"


@pytest.fixture
def admin(db_session: Session) -> User:
    return make_user(db_session, username="boss", full_name="Head Admin", roles=[Role.ADMIN])


@pytest.fixture
def as_admin(client: TestClient, admin: User) -> dict[str, str]:
    return bearer(login(client, "boss").json()["access_token"])


@pytest.fixture
def karim(db_session: Session, admin: User, frozen_clock: Callable[[datetime], None]) -> User:
    """Records about karim around midnight in Kabul (UTC+4:30), 20 to 22 March 2026."""
    karim = make_user(db_session, username="karim", full_name="Karim Rahimi")
    entries = [
        # 19:00 UTC = 23:30 Kabul on the 20th
        (datetime(2026, 3, 20, 19, 0, tzinfo=UTC), admin, AuditAction.CREATE, karim.id),
        # 20:00 UTC = 00:30 Kabul on the 21st
        (datetime(2026, 3, 20, 20, 0, tzinfo=UTC), karim, AuditAction.LOGIN, karim.id),
        # 19:29 UTC = 23:59 Kabul on the 21st
        (datetime(2026, 3, 21, 19, 29, tzinfo=UTC), admin, AuditAction.UPDATE, karim.id),
        # 19:30 UTC = 00:00 Kabul on the 22nd
        (datetime(2026, 3, 21, 19, 30, tzinfo=UTC), None, AuditAction.LOGIN_FAILED, None),
    ]
    for when, actor, action, entity_id in entries:
        frozen_clock(when)
        audit.record(db_session, actor, action, "user", entity_id, f"{action.value} event")
    return karim


def actions(client: TestClient, headers: dict[str, str], **params: object) -> list[str]:
    response = client.get(AUDIT, headers=headers, params=params)
    assert response.status_code == 200, response.text
    return [item["action"] for item in response.json()["items"]]


def test_lists_newest_first_with_the_actor(
    client: TestClient, as_admin: dict[str, str], karim: User
) -> None:
    response = client.get(AUDIT, headers=as_admin, params={"entity_id": karim.id})

    items = response.json()["items"]
    assert [i["action"] for i in items] == ["update", "login", "create"]
    assert items[2]["user"]["username"] == "boss"
    assert items[2]["user"]["full_name"] == "Head Admin"
    assert items[1]["user"]["username"] == "karim"
    assert items[0]["summary"] == "update event"
    assert items[0]["created_at"].startswith("2026-03-21T19:29:00")
    assert "password_hash" not in response.text


def test_a_record_without_actor_has_user_null(
    client: TestClient, as_admin: dict[str, str], karim: User
) -> None:
    items = client.get(AUDIT, headers=as_admin, params={"action": "login_failed"}).json()["items"]

    assert [(i["user"], i["entity_id"]) for i in items] == [(None, None)]


def test_filters(client: TestClient, as_admin: dict[str, str], karim: User) -> None:
    assert actions(client, as_admin, user_id=karim.id) == ["login"]
    assert actions(client, as_admin, action="update") == ["update"]
    assert actions(client, as_admin, entity_type="user", entity_id=karim.id) == [
        "update",
        "login",
        "create",
    ]
    assert actions(client, as_admin, entity_type="student") == []


def test_dates_are_whole_days_in_the_school_time_zone(
    client: TestClient, as_admin: dict[str, str], karim: User
) -> None:
    def on(day: str, **params: object) -> list[str]:
        return actions(client, as_admin, date_from=day, date_to=day, **params)

    assert on("2026-03-20", entity_id=karim.id) == ["create"]
    assert on("2026-03-21", entity_id=karim.id) == ["update", "login"]
    assert on("2026-03-22", action="login_failed") == ["login_failed"]
    assert on("2026-03-21", action="login_failed") == []
    assert actions(client, as_admin, date_from="2026-03-21", entity_id=karim.id) == [
        "update",
        "login",
    ]
    assert actions(client, as_admin, date_to="2026-03-20", entity_id=karim.id) == ["create"]


@pytest.mark.parametrize(
    ("params", "field"),
    [
        ({"date_from": "2026-03-22", "date_to": "2026-03-21"}, "date_to"),
        ({"date_from": "21/03/2026"}, "date_from"),
        ({"action": "dance"}, "action"),
        ({"user_id": 0}, "user_id"),
        ({"page_size": 500}, "page_size"),
    ],
)
def test_validation_errors(
    client: TestClient, as_admin: dict[str, str], params: dict[str, object], field: str
) -> None:
    response = client.get(AUDIT, headers=as_admin, params=params)

    assert response.status_code == 422
    assert field in {f["field"] for f in response.json()["error"]["details"]["fields"]}


def test_needs_audit_read(client: TestClient, db_session: Session) -> None:
    make_user(db_session, username="office", roles=[Role.REGISTRAR, Role.ACCOUNTANT, Role.TEACHER])
    headers = bearer(login(client, "office").json()["access_token"])

    response = client.get(AUDIT, headers=headers)

    assert response.status_code == 403
    assert error_code(response) == "forbidden"
    assert client.get(AUDIT).status_code == 401
