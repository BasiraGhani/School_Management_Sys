"""/sections (P2-03)."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, select
from sqlalchemy.orm import Session

from app.core.audit import AuditAction, AuditLog
from app.core.permissions import Role
from tests.academics.helpers import Y1404, Y1405, YEARS, create_year, field_codes
from tests.auth.helpers import error_code

H = dict[Role, dict[str, str]]
SECTIONS = "/api/v1/sections"


class School:
    """Two years (1405 current, 1404 closed), grades 7 and 8, and two shifts."""

    def __init__(self, client: TestClient, headers: H) -> None:
        admin = headers[Role.ADMIN]
        self.year = create_year(client, admin, Y1405)
        self.old_year = create_year(client, admin, Y1404)
        self.g7 = client.post(
            "/api/v1/grade-levels", headers=admin, json={"name": "Grade 7", "level_number": 7}
        ).json()
        self.g8 = client.post(
            "/api/v1/grade-levels", headers=admin, json={"name": "Grade 8", "level_number": 8}
        ).json()
        self.morning = client.post("/api/v1/shifts", headers=admin, json={"name": "Morning"}).json()
        self.afternoon = client.post(
            "/api/v1/shifts", headers=admin, json={"name": "Afternoon"}
        ).json()

    def body(self, **overrides: Any) -> dict[str, Any]:
        return {
            "academic_year_id": self.year["id"],
            "grade_level_id": self.g7["id"],
            "name": "A",
            "shift_id": self.morning["id"],
            "gender": "girls",
            "capacity": 35,
            "room": "12",
            **overrides,
        }


@pytest.fixture
def school(client: TestClient, headers: H) -> School:
    return School(client, headers)


def add(client: TestClient, headers: H, body: dict[str, Any]) -> dict[str, Any]:
    response = client.post(SECTIONS, headers=headers[Role.REGISTRAR], json=body)
    assert response.status_code == 201, response.text
    result: dict[str, Any] = response.json()
    return result


def close(client: TestClient, headers: H, year: dict[str, Any]) -> None:
    assert (
        client.post(f"{YEARS}/{year['id']}/close", headers=headers[Role.ADMIN]).status_code == 200
    )


# --- create and read --------------------------------------------------------------------------


def test_a_section_includes_year_grade_and_shift_names(
    client: TestClient, headers: H, school: School, db_session: Session
) -> None:
    created = add(client, headers, school.body())

    read = client.get(f"{SECTIONS}/{created['id']}", headers=headers[Role.TEACHER]).json()
    assert read == created
    assert {
        k: read[k]
        for k in ("academic_year_name", "grade_level_name", "grade_level_number", "shift_name")
    } == {
        "academic_year_name": "1405",
        "grade_level_name": "Grade 7",
        "grade_level_number": 7,
        "shift_name": "Morning",
    }
    assert (read["gender"], read["capacity"], read["room"]) == ("girls", 35, "12")
    entry = db_session.scalars(select(AuditLog).where(AuditLog.entity_type == "section")).one()
    assert entry.action == AuditAction.CREATE
    assert entry.changes is not None and entry.changes["gender"] == [None, "girls"]


def test_shift_capacity_and_room_are_optional(
    client: TestClient, headers: H, school: School
) -> None:
    body = school.body(shift_id=None, room="  ")
    del body["capacity"]

    created = add(client, headers, body)

    assert (created["shift_id"], created["shift_name"], created["capacity"], created["room"]) == (
        None,
        None,
        None,
        None,
    )


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({"gender": "both"}, ("gender", "enum")),
        ({"capacity": 0}, ("capacity", "greater_than_equal")),
        ({"name": ""}, ("name", "string_too_short")),
        ({"room": "R" * 51}, ("room", "string_too_long")),
        ({"academic_year_id": 9999}, ("academic_year_id", "not_found")),
        ({"grade_level_id": 9999}, ("grade_level_id", "not_found")),
        ({"shift_id": 9999}, ("shift_id", "not_found")),
        ({"class_teacher_id": 1}, ("class_teacher_id", "extra_forbidden")),
    ],
)
def test_create_validation(
    client: TestClient,
    headers: H,
    school: School,
    change: dict[str, Any],
    expected: tuple[str, str],
) -> None:
    response = client.post(SECTIONS, headers=headers[Role.ADMIN], json=school.body(**change))

    assert response.status_code == 422
    assert expected in field_codes(response)


def test_duplicate_section_name_within_year_and_grade_is_409(
    client: TestClient, headers: H, school: School
) -> None:
    add(client, headers, school.body())

    response = client.post(SECTIONS, headers=headers[Role.ADMIN], json=school.body(gender="boys"))

    assert response.status_code == 409
    assert error_code(response) == "duplicate"
    assert response.json()["error"]["details"]["field"] == "name"
    # The same name in another grade, or another year, is fine.
    add(client, headers, school.body(grade_level_id=school.g8["id"]))
    add(client, headers, school.body(academic_year_id=school.old_year["id"]))


# --- list -------------------------------------------------------------------------------------


def test_list_filters_and_default_order(client: TestClient, headers: H, school: School) -> None:
    add(client, headers, school.body(grade_level_id=school.g8["id"], name="A"))
    add(client, headers, school.body(name="B", gender="boys", shift_id=school.afternoon["id"]))
    add(client, headers, school.body(name="A"))
    add(client, headers, school.body(academic_year_id=school.old_year["id"], name="C"))

    def names(**params: Any) -> list[str]:
        body = client.get(SECTIONS, headers=headers[Role.TEACHER], params=params).json()
        return [f"{s['grade_level_number']}{s['name']}" for s in body["items"]]

    year = school.year["id"]
    assert names(academic_year_id=year) == ["7A", "7B", "8A"]
    assert names(academic_year_id=year, sort="-grade") == ["8A", "7A", "7B"]
    assert names(academic_year_id=year, sort="name") == ["7A", "8A", "7B"]
    assert names(grade_level_id=school.g8["id"]) == ["8A"]
    assert names(shift_id=school.afternoon["id"]) == ["7B"]
    assert names(gender="boys") == ["7B"]
    assert names(academic_year_id=school.old_year["id"]) == ["7C"]
    assert len(names()) == 4
    bad_sort = client.get(SECTIONS, headers=headers[Role.TEACHER], params={"sort": "room"})
    assert field_codes(bad_sort) == {("sort", "invalid_choice")}


def test_listing_sections_takes_a_fixed_number_of_queries(
    client: TestClient, headers: H, school: School, db_session: Session
) -> None:
    for name in "ABCDEF":
        add(client, headers, school.body(name=name))
    statements: list[str] = []

    def count(*args: Any) -> None:
        statements.append(args[2])

    db_session.expire_all()
    engine = db_session.get_bind()
    event.listen(engine, "before_cursor_execute", count)
    try:
        client.get(SECTIONS, headers=headers[Role.TEACHER])
    finally:
        event.remove(engine, "before_cursor_execute", count)

    section_queries = [s for s in statements if "FROM sections" in s]
    assert len(section_queries) == 2  # the page and its total; names come in the same query


# --- update -----------------------------------------------------------------------------------


def test_update_moves_grade_and_shift_and_returns_new_names(
    client: TestClient, headers: H, school: School, db_session: Session
) -> None:
    section = add(client, headers, school.body())

    response = client.patch(
        f"{SECTIONS}/{section['id']}",
        headers=headers[Role.ADMIN],
        json={"grade_level_id": school.g8["id"], "shift_id": school.afternoon["id"], "room": None},
    )

    assert response.status_code == 200
    body = response.json()
    assert (body["grade_level_name"], body["shift_name"], body["room"]) == (
        "Grade 8",
        "Afternoon",
        None,
    )
    entry = db_session.scalars(
        select(AuditLog).where(
            AuditLog.entity_type == "section", AuditLog.action == AuditAction.UPDATE
        )
    ).one()
    assert entry.changes == {
        "grade_level_id": [school.g7["id"], school.g8["id"]],
        "shift_id": [school.morning["id"], school.afternoon["id"]],
        "room": ["12", None],
    }


@pytest.mark.parametrize(
    ("change", "status", "code"),
    [
        ({"name": None}, 422, "validation_error"),
        ({"gender": None}, 422, "validation_error"),
        ({"shift_id": 9999}, 422, "validation_error"),
        ({"academic_year_id": 1}, 422, "validation_error"),
        ({"name": "B"}, 409, "duplicate"),
    ],
)
def test_update_rules(
    client: TestClient, headers: H, school: School, change: dict[str, Any], status: int, code: str
) -> None:
    section = add(client, headers, school.body())
    add(client, headers, school.body(name="B"))

    response = client.patch(f"{SECTIONS}/{section['id']}", headers=headers[Role.ADMIN], json=change)

    assert response.status_code == status
    assert error_code(response) == code


# --- closed years -----------------------------------------------------------------------------


def test_sections_of_a_closed_year_cannot_be_created_changed_or_deleted(
    client: TestClient, headers: H, school: School
) -> None:
    section = add(client, headers, school.body(academic_year_id=school.old_year["id"]))
    close(client, headers, school.old_year)

    for method, url, body in [
        ("post", SECTIONS, school.body(academic_year_id=school.old_year["id"], name="B")),
        ("patch", f"{SECTIONS}/{section['id']}", {"room": "7"}),
        ("delete", f"{SECTIONS}/{section['id']}", None),
    ]:
        response = client.request(method, url, headers=headers[Role.ADMIN], json=body)
        assert response.status_code == 409, method
        assert error_code(response) == "year_closed"
    assert (
        client.get(f"{SECTIONS}/{section['id']}", headers=headers[Role.TEACHER]).status_code == 200
    )


# --- delete -----------------------------------------------------------------------------------


def test_delete_a_section(client: TestClient, headers: H, school: School) -> None:
    section = add(client, headers, school.body())

    assert (
        client.delete(f"{SECTIONS}/{section['id']}", headers=headers[Role.REGISTRAR]).status_code
        == 204
    )
    assert client.get(f"{SECTIONS}/{section['id']}", headers=headers[Role.ADMIN]).status_code == 404


def test_grades_shifts_and_years_with_sections_cannot_be_deleted(
    client: TestClient, headers: H, school: School
) -> None:
    add(client, headers, school.body(academic_year_id=school.old_year["id"]))

    for url in (
        f"/api/v1/grade-levels/{school.g7['id']}",
        f"/api/v1/shifts/{school.morning['id']}",
        f"{YEARS}/{school.old_year['id']}",
    ):
        response = client.delete(url, headers=headers[Role.ADMIN])
        assert response.status_code == 409, url
        assert error_code(response) == "has_dependents"


# --- rule 28 ----------------------------------------------------------------------------------


@pytest.mark.parametrize("role", [Role.TEACHER, Role.ACCOUNTANT])
def test_writes_need_academics_manage(
    client: TestClient, headers: H, school: School, role: Role
) -> None:
    section = add(client, headers, school.body())
    url = f"{SECTIONS}/{section['id']}"

    assert (
        client.post(SECTIONS, headers=headers[role], json=school.body(name="B")).status_code == 403
    )
    assert client.patch(url, headers=headers[role], json={"room": "1"}).status_code == 403
    assert client.delete(url, headers=headers[role]).status_code == 403
    assert client.get(url, headers=headers[role]).status_code == 200


def test_signed_out_is_401(client: TestClient) -> None:
    assert client.get(SECTIONS).status_code == 401
    assert client.get(f"{SECTIONS}/1").status_code == 401


@pytest.mark.parametrize(
    ("method", "body"), [("get", None), ("patch", {"room": "1"}), ("delete", None)]
)
def test_unknown_section_is_404(client: TestClient, headers: H, method: str, body: Any) -> None:
    response = client.request(method, f"{SECTIONS}/9999", headers=headers[Role.ADMIN], json=body)

    assert response.status_code == 404
    assert error_code(response) == "not_found"
