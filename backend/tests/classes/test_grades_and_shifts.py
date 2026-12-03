"""/grade-levels and /shifts (P2-03)."""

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
GRADES = "/api/v1/grade-levels"
SHIFTS = "/api/v1/shifts"


def post(client: TestClient, headers: H, url: str, body: dict[str, Any]) -> dict[str, Any]:
    response = client.post(url, headers=headers[Role.REGISTRAR], json=body)
    assert response.status_code == 201, response.text
    result: dict[str, Any] = response.json()
    return result


# --- grade levels -----------------------------------------------------------------------------


def test_grades_are_created_and_listed_in_level_order(
    client: TestClient, headers: H, db_session: Session
) -> None:
    post(client, headers, GRADES, {"name": "Grade 10", "level_number": 10})
    two = post(client, headers, GRADES, {"name": " Grade 2 ", "level_number": 2})

    assert two["name"] == "Grade 2"
    listed = client.get(GRADES, headers=headers[Role.TEACHER]).json()
    assert [g["level_number"] for g in listed["items"]] == [2, 10]
    one = client.get(f"{GRADES}/{two['id']}", headers=headers[Role.ACCOUNTANT]).json()
    assert one == {"id": two["id"], "name": "Grade 2", "level_number": 2}
    entry = db_session.scalars(
        select(AuditLog).where(
            AuditLog.entity_type == "grade_level", AuditLog.entity_id == two["id"]
        )
    ).one()
    assert entry.action == AuditAction.CREATE


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"name": "Grade 1", "level_number": 9}, "name"),
        ({"name": "First", "level_number": 1}, "level_number"),
    ],
)
def test_grade_name_and_level_are_unique(
    client: TestClient, headers: H, body: dict[str, Any], field: str
) -> None:
    post(client, headers, GRADES, {"name": "Grade 1", "level_number": 1})

    response = client.post(GRADES, headers=headers[Role.ADMIN], json=body)

    assert response.status_code == 409
    assert error_code(response) == "duplicate"
    assert response.json()["error"]["details"]["field"] == field


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ({"name": "X", "level_number": 0}, ("level_number", "greater_than_equal")),
        ({"name": "X", "level_number": 21}, ("level_number", "less_than_equal")),
        ({"name": "", "level_number": 1}, ("name", "string_too_short")),
        ({"name": "X" * 51, "level_number": 1}, ("name", "string_too_long")),
        ({"level_number": 1}, ("name", "missing")),
    ],
)
def test_grade_validation(
    client: TestClient, headers: H, body: dict[str, Any], expected: tuple[str, str]
) -> None:
    response = client.post(GRADES, headers=headers[Role.ADMIN], json=body)

    assert response.status_code == 422
    assert expected in field_codes(response)


def test_update_and_delete_a_grade(client: TestClient, headers: H) -> None:
    grade = post(client, headers, GRADES, {"name": "Grade 1", "level_number": 1})
    post(client, headers, GRADES, {"name": "Grade 2", "level_number": 2})
    url = f"{GRADES}/{grade['id']}"

    renamed = client.patch(url, headers=headers[Role.ADMIN], json={"name": "First grade"})
    assert renamed.json()["name"] == "First grade"
    clash = client.patch(url, headers=headers[Role.ADMIN], json={"level_number": 2})
    assert error_code(clash) == "duplicate"
    keep_own = client.patch(url, headers=headers[Role.ADMIN], json={"level_number": 1})
    assert keep_own.status_code == 200
    cleared = client.patch(url, headers=headers[Role.ADMIN], json={"name": None})
    assert field_codes(cleared) == {("name", "required")}

    assert client.delete(url, headers=headers[Role.REGISTRAR]).status_code == 204
    assert client.get(url, headers=headers[Role.ADMIN]).status_code == 404


# --- shifts -----------------------------------------------------------------------------------


def test_shifts_are_listed_by_start_time_with_untimed_ones_last(
    client: TestClient, headers: H
) -> None:
    post(client, headers, SHIFTS, {"name": "Evening"})
    post(client, headers, SHIFTS, {"name": "Afternoon", "start_time": "12:30", "end_time": "17:00"})
    morning = post(
        client, headers, SHIFTS, {"name": "Morning", "start_time": "07:30:00", "end_time": "12:00"}
    )

    assert (morning["start_time"], morning["end_time"]) == ("07:30:00", "12:00:00")
    listed = client.get(SHIFTS, headers=headers[Role.TEACHER]).json()
    assert [s["name"] for s in listed["items"]] == ["Morning", "Afternoon", "Evening"]


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        (
            {"name": "M", "start_time": "12:00", "end_time": "07:00"},
            ("end_time", "end_before_start"),
        ),
        (
            {"name": "M", "start_time": "12:00", "end_time": "12:00"},
            ("end_time", "end_before_start"),
        ),
        ({"name": "M", "start_time": "25:00"}, ("start_time", "time_parsing")),
        ({"name": "  "}, ("name", "string_too_short")),
    ],
)
def test_shift_validation(
    client: TestClient, headers: H, body: dict[str, Any], expected: tuple[str, str]
) -> None:
    response = client.post(SHIFTS, headers=headers[Role.ADMIN], json=body)

    assert response.status_code == 422
    assert expected in field_codes(response)


def test_update_a_shift(client: TestClient, headers: H, db_session: Session) -> None:
    shift = post(
        client, headers, SHIFTS, {"name": "Morning", "start_time": "07:30", "end_time": "12:00"}
    )
    post(client, headers, SHIFTS, {"name": "Afternoon"})
    url = f"{SHIFTS}/{shift['id']}"

    later_start = client.patch(url, headers=headers[Role.ADMIN], json={"start_time": "12:30"})
    assert field_codes(later_start) == {("end_time", "end_before_start")}
    assert (
        error_code(client.patch(url, headers=headers[Role.ADMIN], json={"name": "Afternoon"}))
        == "duplicate"
    )
    cleared = client.patch(
        url, headers=headers[Role.ADMIN], json={"end_time": None, "start_time": "08:00"}
    )
    assert (cleared.json()["start_time"], cleared.json()["end_time"]) == ("08:00:00", None)

    entry = db_session.scalars(
        select(AuditLog).where(
            AuditLog.entity_type == "shift", AuditLog.action == AuditAction.UPDATE
        )
    ).one()
    assert entry.changes == {"start_time": ["07:30:00", "08:00:00"], "end_time": ["12:00:00", None]}


def test_delete_a_shift(client: TestClient, headers: H) -> None:
    shift = post(client, headers, SHIFTS, {"name": "Morning"})

    assert client.delete(f"{SHIFTS}/{shift['id']}", headers=headers[Role.ADMIN]).status_code == 204
    assert client.get(f"{SHIFTS}/{shift['id']}", headers=headers[Role.ADMIN]).status_code == 404


# --- rule 28 ----------------------------------------------------------------------------------


@pytest.mark.parametrize("url", [GRADES, SHIFTS])
@pytest.mark.parametrize("role", [Role.TEACHER, Role.ACCOUNTANT])
def test_writes_need_academics_manage(client: TestClient, headers: H, url: str, role: Role) -> None:
    existing = post(
        client, headers, url, {"name": "X", "level_number": 1} if url == GRADES else {"name": "X"}
    )
    body = {"name": "Y", "level_number": 2} if url == GRADES else {"name": "Y"}

    assert client.post(url, headers=headers[role], json=body).status_code == 403
    assert (
        client.patch(
            f"{url}/{existing['id']}", headers=headers[role], json={"name": "Z"}
        ).status_code
        == 403
    )
    assert client.delete(f"{url}/{existing['id']}", headers=headers[role]).status_code == 403
    assert client.get(url, headers=headers[role]).status_code == 200


@pytest.mark.parametrize("url", [GRADES, SHIFTS])
def test_signed_out_is_401(client: TestClient, url: str) -> None:
    assert client.get(url).status_code == 401
    assert client.post(url, json={}).status_code == 401


@pytest.mark.parametrize("url", [GRADES, SHIFTS])
@pytest.mark.parametrize(
    ("method", "body"), [("get", None), ("patch", {"name": "x"}), ("delete", None)]
)
def test_unknown_id_is_404(
    client: TestClient, headers: H, url: str, method: str, body: Any
) -> None:
    response = client.request(method, f"{url}/9999", headers=headers[Role.ADMIN], json=body)

    assert response.status_code == 404
    assert error_code(response) == "not_found"
