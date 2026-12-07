"""Announcements (P8-03). Now is 14 Oct 2026, 06:00 UTC."""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import AuditAction, AuditLog
from app.core.permissions import Role
from tests.academics.helpers import field_codes
from tests.auth.helpers import error_code

H = dict[Role, dict[str, str]]
NOW = datetime(2026, 10, 14, 6, 0, tzinfo=UTC)
URL = "/api/v1/announcements"


@pytest.fixture
def admin(headers: H, frozen_clock: Callable[[datetime], None]) -> dict[str, str]:
    frozen_clock(NOW)
    return headers[Role.ADMIN]


def post(client: TestClient, admin: dict[str, str], **body: Any) -> dict[str, Any]:
    response = client.post(
        URL,
        headers=admin,
        json={"title": "Notice", "body": "Text", "audience": "all_staff", **body},
    )
    assert response.status_code == 201, response.text
    result: dict[str, Any] = response.json()
    return result


def active_titles(client: TestClient, headers: dict[str, str]) -> list[str]:
    response = client.get(f"{URL}/active", headers=headers)
    assert response.status_code == 200, response.text
    return [a["title"] for a in response.json()["items"]]


def test_only_published_unexpired_announcements_are_active(
    client: TestClient, headers: H, admin: dict[str, str]
) -> None:
    post(client, admin, title="Draft")
    post(client, admin, title="Scheduled", published_at="2026-10-20T00:00:00Z")
    post(
        client,
        admin,
        title="Expired",
        published_at="2026-10-01T00:00:00Z",
        expires_at="2026-10-10T00:00:00Z",
    )
    post(client, admin, title="Older", published_at="2026-10-01T00:00:00Z")
    post(
        client,
        admin,
        title="Live",
        published_at="2026-10-13T00:00:00Z",
        expires_at="2026-10-30T00:00:00Z",
    )

    assert active_titles(client, headers[Role.ACCOUNTANT]) == ["Live", "Older"]
    states = {a["title"]: a["state"] for a in client.get(URL, headers=admin).json()["items"]}
    assert states == {
        "Draft": "draft",
        "Scheduled": "scheduled",
        "Expired": "expired",
        "Older": "live",
        "Live": "live",
    }


def test_teacher_announcements_are_only_for_teachers(
    client: TestClient, headers: H, admin: dict[str, str]
) -> None:
    post(client, admin, title="Everyone", published_at="2026-10-01T00:00:00Z")
    post(client, admin, title="Teachers", audience="teachers", published_at="2026-10-02T00:00:00Z")

    assert active_titles(client, headers[Role.TEACHER]) == ["Teachers", "Everyone"]
    assert active_titles(client, headers[Role.REGISTRAR]) == ["Everyone"]
    assert active_titles(client, headers[Role.ADMIN]) == ["Everyone"]


def test_the_body_is_kept_as_typed(client: TestClient, headers: H, admin: dict[str, str]) -> None:
    body = "Line one\nLine two <script>alert(1)</script>"
    post(client, admin, body=body, published_at="2026-10-01T00:00:00Z")

    shown = client.get(f"{URL}/active", headers=headers[Role.TEACHER]).json()["items"][0]

    assert shown["body"] == body


def test_editing_publishing_and_deleting_are_audited(
    client: TestClient, admin: dict[str, str], db_session: Session
) -> None:
    created = post(client, admin)

    published = client.patch(
        f"{URL}/{created['id']}", headers=admin, json={"published_at": "2026-10-14T05:00:00Z"}
    )
    unpublished = client.patch(f"{URL}/{created['id']}", headers=admin, json={"published_at": None})
    deleted = client.delete(f"{URL}/{created['id']}", headers=admin)

    assert published.json()["state"] == "live"
    assert unpublished.json()["state"] == "draft"
    assert deleted.status_code == 204
    assert client.get(f"{URL}/{created['id']}", headers=admin).status_code == 404
    actions = [
        a.action
        for a in db_session.scalars(
            select(AuditLog).where(AuditLog.entity_type == "announcement").order_by(AuditLog.id)
        )
    ]
    assert actions == [
        AuditAction.CREATE,
        AuditAction.UPDATE,
        AuditAction.UPDATE,
        AuditAction.DELETE,
    ]


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ({"title": " "}, ("title", "string_too_short")),
        ({"audience": "parents"}, ("audience", "enum")),
        ({"published_at": "2026-10-14T05:00:00"}, ("published_at", "timezone_aware")),
        (
            {"published_at": "2026-10-14T05:00:00Z", "expires_at": "2026-10-14T05:00:00Z"},
            ("expires_at", "end_before_start"),
        ),
    ],
)
def test_bad_announcements_are_refused(
    client: TestClient, admin: dict[str, str], body: dict[str, Any], expected: tuple[str, str]
) -> None:
    response = client.post(
        URL,
        headers=admin,
        json={"title": "Notice", "body": "Text", "audience": "all_staff", **body},
    )

    assert expected in field_codes(response)


def test_an_edit_cannot_make_it_expire_before_it_is_published(
    client: TestClient, admin: dict[str, str]
) -> None:
    created = post(client, admin, published_at="2026-10-14T05:00:00Z")

    response = client.patch(
        f"{URL}/{created['id']}", headers=admin, json={"expires_at": "2026-10-13T00:00:00Z"}
    )
    blank = client.patch(f"{URL}/{created['id']}", headers=admin, json={"title": None})

    assert ("expires_at", "end_before_start") in field_codes(response)
    assert ("title", "required") in field_codes(blank)


@pytest.mark.parametrize("role", [Role.ACCOUNTANT, Role.TEACHER])
def test_only_managers_manage(
    client: TestClient, headers: H, admin: dict[str, str], role: Role
) -> None:
    created = post(client, admin)
    other = headers[role]

    for response in (
        client.get(URL, headers=other),
        client.post(URL, headers=other, json={"title": "x", "body": "x", "audience": "all_staff"}),
        client.patch(f"{URL}/{created['id']}", headers=other, json={"title": "x"}),
        client.delete(f"{URL}/{created['id']}", headers=other),
    ):
        assert (response.status_code, error_code(response)) == (403, "forbidden")
    assert client.get(f"{URL}/active").status_code == 401


@pytest.mark.parametrize(
    ("method", "body"), [("get", None), ("patch", {"title": "x"}), ("delete", None)]
)
def test_unknown_announcements_are_404(
    client: TestClient, admin: dict[str, str], method: str, body: Any
) -> None:
    response = client.request(method, f"{URL}/9999", headers=admin, json=body)

    assert (response.status_code, error_code(response)) == (404, "not_found")
