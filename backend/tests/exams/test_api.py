"""Exams (P6-01)."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import AuditLog
from app.core.permissions import Role
from tests.academics.helpers import Y1404, Y1405, YEARS, create_year, field_codes
from tests.auth.helpers import error_code

H = dict[Role, dict[str, str]]
EXAMS = "/api/v1/exams"


@pytest.fixture
def year(client: TestClient, headers: H) -> dict[str, Any]:
    return create_year(client, headers[Role.ADMIN], Y1405)


def create(client: TestClient, headers: H, year: dict[str, Any], **body: Any) -> Any:
    payload = {"academic_year_id": year["id"], "name": "Midterm", "kind": "midterm", **body}
    return client.post(EXAMS, headers=headers[Role.ADMIN], json=payload)


# --- create, read, list -----------------------------------------------------------------------


@pytest.mark.parametrize(("kind", "expected"), [("midterm", 40), ("final", 60), ("retake", 100)])
def test_max_marks_default_from_settings(
    client: TestClient, headers: H, year: dict[str, Any], kind: str, expected: int
) -> None:
    response = create(client, headers, year, kind=kind, name=kind.title())

    assert response.status_code == 201, response.text
    exam = response.json()
    assert (exam["max_marks"], exam["status"], exam["academic_year_name"]) == (
        expected,
        "draft",
        "1405",
    )


def test_max_marks_can_be_given(client: TestClient, headers: H, year: dict[str, Any]) -> None:
    assert create(client, headers, year, max_marks=50).json()["max_marks"] == 50


def test_one_exam_per_kind_per_year(client: TestClient, headers: H, year: dict[str, Any]) -> None:
    create(client, headers, year)

    again = create(client, headers, year, name="Second midterm")
    other_year = create(client, headers, create_year(client, headers[Role.ADMIN], Y1404))

    assert again.status_code == 409
    assert error_code(again) == "duplicate"
    assert again.json()["error"]["details"]["field"] == "kind"
    assert other_year.status_code == 201


def test_terms_and_dates_belong_to_the_year(
    client: TestClient, headers: H, year: dict[str, Any]
) -> None:
    old = create_year(client, headers[Role.ADMIN], Y1404)
    term = client.post(
        f"{YEARS}/{old['id']}/terms",
        headers=headers[Role.ADMIN],
        json={"name": "First", "start_date": "2025-03-21", "end_date": "2025-09-21"},
    ).json()

    response = create(
        client,
        headers,
        year,
        term_id=term["id"],
        start_date="2026-03-01",
        end_date="2026-04-01",
    )

    assert field_codes(response) == {
        ("term_id", "other_year"),
        ("start_date", "outside_year"),
    }
    backwards = create(client, headers, year, start_date="2026-05-10", end_date="2026-05-01")
    assert ("end_date", "end_before_start") in field_codes(backwards)


def test_list_by_year_in_exam_order(client: TestClient, headers: H, year: dict[str, Any]) -> None:
    for kind in ("retake", "final", "midterm"):
        create(client, headers, year, kind=kind, name=kind.title())

    listed = client.get(
        EXAMS, headers=headers[Role.TEACHER], params={"academic_year_id": year["id"]}
    ).json()

    assert [e["kind"] for e in listed["items"]] == ["midterm", "final", "retake"]
    one = client.get(f"{EXAMS}/{listed['items'][0]['id']}", headers=headers[Role.TEACHER])
    assert one.json()["name"] == "Midterm"


# --- update and delete ------------------------------------------------------------------------


def test_update_an_exam(
    client: TestClient, headers: H, year: dict[str, Any], db_session: Session
) -> None:
    exam = create(client, headers, year).json()

    response = client.patch(
        f"{EXAMS}/{exam['id']}",
        headers=headers[Role.ADMIN],
        json={"name": "Midyear", "max_marks": 45, "start_date": "2026-09-01"},
    )

    assert response.status_code == 200, response.text
    assert (response.json()["name"], response.json()["max_marks"]) == ("Midyear", 45)
    entry = db_session.scalars(
        select(AuditLog).where(AuditLog.entity_type == "exam").order_by(AuditLog.id.desc())
    ).first()
    assert entry is not None and entry.changes is not None
    assert entry.changes["max_marks"] == [40, 45]


def test_name_and_max_marks_cannot_be_cleared(
    client: TestClient, headers: H, year: dict[str, Any]
) -> None:
    exam = create(client, headers, year).json()

    response = client.patch(
        f"{EXAMS}/{exam['id']}", headers=headers[Role.ADMIN], json={"max_marks": None}
    )

    assert ("max_marks", "required") in field_codes(response)


def test_max_marks_cannot_change_once_marks_exist(
    client: TestClient,
    headers: H,
    year: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Marks arrive in P6-02; the rule is wired through `has_marks`."""
    from app.modules.exams import service

    exam = create(client, headers, year).json()
    monkeypatch.setattr(service, "has_marks", lambda db, exam: True)

    changed = client.patch(
        f"{EXAMS}/{exam['id']}", headers=headers[Role.ADMIN], json={"max_marks": 50}
    )
    renamed = client.patch(f"{EXAMS}/{exam['id']}", headers=headers[Role.ADMIN], json={"name": "X"})

    assert (changed.status_code, error_code(changed)) == (409, "marks_exist")
    assert renamed.status_code == 200


def test_delete_an_exam(client: TestClient, headers: H, year: dict[str, Any]) -> None:
    exam = create(client, headers, year).json()

    assert client.delete(f"{EXAMS}/{exam['id']}", headers=headers[Role.ADMIN]).status_code == 204
    assert client.get(f"{EXAMS}/{exam['id']}", headers=headers[Role.ADMIN]).status_code == 404


def test_nothing_changes_in_a_closed_year(client: TestClient, headers: H) -> None:
    admin = headers[Role.ADMIN]
    create_year(client, admin, Y1405)  # current
    old = create_year(client, admin, Y1404)
    exam = create(client, headers, old).json()
    client.post(f"{YEARS}/{old['id']}/close", headers=admin)

    assert error_code(create(client, headers, old, kind="final")) == "year_closed"
    assert (
        error_code(client.patch(f"{EXAMS}/{exam['id']}", headers=admin, json={"name": "X"}))
        == "year_closed"
    )
    assert error_code(client.post(f"{EXAMS}/{exam['id']}/open", headers=admin)) == "year_closed"


# --- status -----------------------------------------------------------------------------------


def test_status_moves_draft_open_closed(
    client: TestClient, headers: H, year: dict[str, Any], db_session: Session
) -> None:
    admin = headers[Role.ADMIN]
    exam = create(client, headers, year).json()
    url = f"{EXAMS}/{exam['id']}"

    assert error_code(client.post(f"{url}/close", headers=admin)) == "invalid_transition"
    assert client.post(f"{url}/open", headers=admin).json()["status"] == "open"
    again = client.post(f"{url}/open", headers=admin)
    assert (again.status_code, error_code(again)) == (409, "invalid_transition")
    assert again.json()["error"]["details"] == {"from": "open", "to": "open"}
    assert client.post(f"{url}/close", headers=admin).json()["status"] == "closed"
    assert error_code(client.post(f"{url}/open", headers=admin)) == "invalid_transition"
    actions = db_session.scalars(
        select(AuditLog.action).where(AuditLog.entity_type == "exam").order_by(AuditLog.id)
    ).all()
    assert actions == ["create", "update", "lock"]


def test_an_admin_reopens_a_closed_exam_with_a_reason(
    client: TestClient, headers: H, year: dict[str, Any], db_session: Session
) -> None:
    admin = headers[Role.ADMIN]
    exam = create(client, headers, year).json()
    url = f"{EXAMS}/{exam['id']}"
    draft = client.post(f"{url}/reopen", headers=admin, json={"reason": "Typo"})
    client.post(f"{url}/open", headers=admin)
    client.post(f"{url}/close", headers=admin)

    no_reason = client.post(f"{url}/reopen", headers=admin, json={})
    response = client.post(f"{url}/reopen", headers=admin, json={"reason": "A sheet was wrong"})

    assert error_code(draft) == "invalid_transition"
    assert no_reason.status_code == 422
    assert response.status_code == 200
    assert response.json()["status"] == "open"
    entry = db_session.scalars(
        select(AuditLog).where(AuditLog.entity_type == "exam").order_by(AuditLog.id.desc())
    ).first()
    assert entry is not None
    assert entry.action == "unlock"
    assert entry.summary == "Reopened exam 'Midterm': A sheet was wrong"


def test_only_admins_reopen(
    client: TestClient, year: dict[str, Any], db_session: Session, headers: H
) -> None:
    """`exams:manage` is admin-only today; reopening also checks the admin role itself."""
    from app.modules.exams import service
    from app.modules.users.models import User

    admin = headers[Role.ADMIN]
    exam = create(client, headers, year).json()
    client.post(f"{EXAMS}/{exam['id']}/open", headers=admin)
    client.post(f"{EXAMS}/{exam['id']}/close", headers=admin)
    registrar = db_session.scalars(select(User).where(User.username == "as-registrar")).one()

    with pytest.raises(Exception) as refused:
        service.reopen_exam(
            db_session, actor=registrar, exam=service.get_exam(db_session, exam["id"]), reason="x"
        )

    assert getattr(refused.value, "code", None) == "forbidden"


# --- rule 28 ----------------------------------------------------------------------------------


@pytest.mark.parametrize("role", [Role.REGISTRAR, Role.ACCOUNTANT, Role.TEACHER])
def test_changes_need_exams_manage(
    client: TestClient, headers: H, year: dict[str, Any], role: Role
) -> None:
    exam = create(client, headers, year).json()
    url = f"{EXAMS}/{exam['id']}"
    user = headers[role]
    body = {"academic_year_id": year["id"], "name": "Final", "kind": "final"}

    assert client.post(EXAMS, headers=user, json=body).status_code == 403
    assert client.patch(url, headers=user, json={"name": "X"}).status_code == 403
    assert client.delete(url, headers=user).status_code == 403
    for action in ("open", "close"):
        assert client.post(f"{url}/{action}", headers=user).status_code == 403
    assert client.post(f"{url}/reopen", headers=user, json={"reason": "x"}).status_code == 403
    assert client.get(url, headers=user).status_code == 200  # academics:read


def test_reading_needs_sign_in(client: TestClient) -> None:
    assert client.get(EXAMS).status_code == 401


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"name": "X", "kind": "midterm"}, "academic_year_id"),
        ({"academic_year_id": 1, "name": "X", "kind": "monthly"}, "kind"),
        ({"academic_year_id": 1, "name": "X", "kind": "final", "max_marks": 0}, "max_marks"),
        ({"academic_year_id": 1, "name": "", "kind": "final"}, "name"),
    ],
)
def test_invalid_bodies_are_422(
    client: TestClient, headers: H, year: dict[str, Any], body: dict[str, Any], field: str
) -> None:
    response = client.post(EXAMS, headers=headers[Role.ADMIN], json=body)

    assert response.status_code == 422
    assert field in {f for f, _ in field_codes(response)}


def test_an_unknown_year_is_a_field_error(client: TestClient, headers: H) -> None:
    response = client.post(
        EXAMS,
        headers=headers[Role.ADMIN],
        json={"academic_year_id": 999, "name": "X", "kind": "final"},
    )

    assert ("academic_year_id", "not_found") in field_codes(response)


@pytest.mark.parametrize(
    ("method", "suffix", "body"),
    [
        ("get", "", None),
        ("patch", "", {"name": "X"}),
        ("delete", "", None),
        ("post", "/open", None),
        ("post", "/close", None),
        ("post", "/reopen", {"reason": "x"}),
    ],
)
def test_unknown_exams_are_404(
    client: TestClient, headers: H, method: str, suffix: str, body: Any
) -> None:
    response = client.request(
        method, f"{EXAMS}/9999{suffix}", headers=headers[Role.ADMIN], json=body
    )

    assert response.status_code == 404
    assert error_code(response) == "not_found"
