"""/academic-years (P2-02)."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.audit import AuditAction, AuditLog
from app.core.permissions import Role
from app.modules.academics.models import AcademicYear
from tests.academics.helpers import (
    Y1404,
    Y1405,
    Y1406,
    YEARS,
    create_year,
    field_codes,
)
from tests.auth.helpers import error_code

H = dict[Role, dict[str, str]]


def current_names(db: Session) -> list[str]:
    return list(db.scalars(select(AcademicYear.name).where(AcademicYear.is_current.is_(True))))


# --- create, read, list -----------------------------------------------------------------------


def test_the_first_year_becomes_current_and_active(client: TestClient, headers: H) -> None:
    first = create_year(client, headers[Role.REGISTRAR], Y1405)
    second = create_year(client, headers[Role.REGISTRAR], Y1406)

    assert (first["is_current"], first["status"]) == (True, "active")
    assert (second["is_current"], second["status"]) == (False, "planning")


def test_read_and_list_years_newest_first(client: TestClient, headers: H) -> None:
    for body in (Y1404, Y1406, Y1405):
        create_year(client, headers[Role.ADMIN], body)

    listed = client.get(YEARS, headers=headers[Role.TEACHER]).json()
    assert [y["name"] for y in listed["items"]] == ["1406", "1405", "1404"]
    assert listed["total"] == 3
    by_name = client.get(YEARS, headers=headers[Role.ACCOUNTANT], params={"sort": "name"}).json()
    assert [y["name"] for y in by_name["items"]] == ["1404", "1405", "1406"]
    current = client.get(YEARS, headers=headers[Role.TEACHER], params={"is_current": True}).json()
    assert [y["name"] for y in current["items"]] == ["1404"]

    year_id = listed["items"][0]["id"]
    assert client.get(f"{YEARS}/{year_id}", headers=headers[Role.TEACHER]).json()["name"] == "1406"


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ({**Y1405, "end_date": "2026-03-21"}, ("end_date", "end_before_start")),
        ({**Y1405, "end_date": "2026-03-01"}, ("end_date", "end_before_start")),
        ({**Y1405, "name": "  "}, ("name", "string_too_short")),
        ({"name": "1405", "start_date": "2026-03-21"}, ("end_date", "missing")),
        ({**Y1405, "start_date": "21/03/2026"}, ("start_date", "date_from_datetime_parsing")),
        ({**Y1405, "is_current": True}, ("is_current", "extra_forbidden")),
    ],
)
def test_create_validation(
    client: TestClient, headers: H, body: dict[str, Any], expected: tuple[str, str]
) -> None:
    response = client.post(YEARS, headers=headers[Role.ADMIN], json=body)

    assert response.status_code == 422
    assert expected in field_codes(response)


@pytest.mark.parametrize(
    "dates",
    [
        {"start_date": "2026-03-20", "end_date": "2026-06-01"},  # starts on 1404's last day
        {"start_date": "2025-01-01", "end_date": "2025-03-21"},  # ends on 1404's first day
        {"start_date": "2025-06-01", "end_date": "2025-07-01"},  # inside 1404
        {"start_date": "2025-01-01", "end_date": "2027-01-01"},  # around 1404
    ],
)
def test_years_may_not_overlap(client: TestClient, headers: H, dates: dict[str, str]) -> None:
    create_year(client, headers[Role.ADMIN], Y1404)

    response = client.post(YEARS, headers=headers[Role.ADMIN], json={"name": "X", **dates})

    assert response.status_code == 409
    assert error_code(response) == "date_overlap"
    assert response.json()["error"]["details"]["other_name"] == "1404"


def test_adjacent_years_are_fine(client: TestClient, headers: H) -> None:
    create_year(client, headers[Role.ADMIN], Y1404)

    assert client.post(YEARS, headers=headers[Role.ADMIN], json=Y1405).status_code == 201


def test_duplicate_name_is_409(client: TestClient, headers: H) -> None:
    create_year(client, headers[Role.ADMIN], Y1405)

    response = client.post(YEARS, headers=headers[Role.ADMIN], json={**Y1406, "name": "1405"})

    assert response.status_code == 409
    assert error_code(response) == "duplicate"


# --- update -----------------------------------------------------------------------------------


def test_update_name_and_dates(client: TestClient, headers: H, db_session: Session) -> None:
    year = create_year(client, headers[Role.ADMIN], Y1405)

    response = client.patch(
        f"{YEARS}/{year['id']}",
        headers=headers[Role.REGISTRAR],
        json={"name": "1405-1406", "end_date": "2027-03-19"},
    )

    assert response.status_code == 200
    assert (response.json()["name"], response.json()["end_date"]) == ("1405-1406", "2027-03-19")
    entry = db_session.scalars(
        select(AuditLog).where(
            AuditLog.entity_type == "academic_year", AuditLog.action == AuditAction.UPDATE
        )
    ).one()
    assert entry.changes == {
        "name": ["1405", "1405-1406"],
        "end_date": ["2027-03-20", "2027-03-19"],
    }


@pytest.mark.parametrize(
    ("change", "status", "code"),
    [
        ({"end_date": "2026-03-01"}, 422, "validation_error"),
        ({"name": None}, 422, "validation_error"),
        ({"start_date": "2026-03-20"}, 409, "date_overlap"),  # would overlap 1404
        ({"name": "1404"}, 409, "duplicate"),
    ],
)
def test_update_rules(
    client: TestClient, headers: H, change: dict[str, Any], status: int, code: str
) -> None:
    create_year(client, headers[Role.ADMIN], Y1404)
    year = create_year(client, headers[Role.ADMIN], Y1405)

    response = client.patch(f"{YEARS}/{year['id']}", headers=headers[Role.ADMIN], json=change)

    assert response.status_code == status
    assert error_code(response) == code


# --- exactly one current year -----------------------------------------------------------------


def test_exactly_one_year_is_current_after_any_sequence_of_calls(
    client: TestClient, headers: H, db_session: Session
) -> None:
    admin = headers[Role.ADMIN]
    y4 = create_year(client, admin, Y1404)["id"]
    assert current_names(db_session) == ["1404"]
    y5 = create_year(client, admin, Y1405)["id"]
    y6 = create_year(client, admin, Y1406)["id"]

    steps = [
        ("post", f"{YEARS}/{y6}/set-current", ["1406"]),
        ("post", f"{YEARS}/{y6}/set-current", ["1406"]),  # again: no change
        ("post", f"{YEARS}/{y4}/set-current", ["1404"]),
        ("post", f"{YEARS}/{y6}/close", ["1404"]),
        ("post", f"{YEARS}/{y6}/set-current", ["1404"]),  # refused: closed
        ("post", f"{YEARS}/{y4}/close", ["1404"]),  # refused: current
        ("post", f"{YEARS}/{y5}/set-current", ["1405"]),
        ("delete", f"{YEARS}/{y5}", ["1405"]),  # refused: current while others exist
        ("post", f"{YEARS}/{y6}/reopen", ["1405"]),
        ("post", f"{YEARS}/{y6}/set-current", ["1406"]),
        ("delete", f"{YEARS}/{y4}", ["1406"]),
        ("delete", f"{YEARS}/{y5}", ["1406"]),
        ("delete", f"{YEARS}/{y6}", []),  # the only year: allowed
    ]
    for method, path, expected in steps:
        client.request(method, path, headers=admin)
        assert current_names(db_session) == expected, (method, path)


def test_set_current_moves_the_flag_and_activates_a_planned_year(
    client: TestClient, headers: H
) -> None:
    create_year(client, headers[Role.ADMIN], Y1405)
    planned = create_year(client, headers[Role.ADMIN], Y1406)

    response = client.post(f"{YEARS}/{planned['id']}/set-current", headers=headers[Role.REGISTRAR])

    assert (response.json()["is_current"], response.json()["status"]) == (True, "active")


def test_a_closed_year_cannot_be_made_current(client: TestClient, headers: H) -> None:
    create_year(client, headers[Role.ADMIN], Y1405)
    other = create_year(client, headers[Role.ADMIN], Y1406)
    client.post(f"{YEARS}/{other['id']}/close", headers=headers[Role.ADMIN])

    response = client.post(f"{YEARS}/{other['id']}/set-current", headers=headers[Role.ADMIN])

    assert response.status_code == 409
    assert error_code(response) == "year_closed"


def test_the_database_allows_only_one_current_year(db_session: Session) -> None:
    from datetime import date

    db_session.add(
        AcademicYear(
            name="a", start_date=date(2020, 1, 1), end_date=date(2020, 6, 1), is_current=True
        )
    )
    db_session.add(AcademicYear(name="b", start_date=date(2021, 1, 1), end_date=date(2021, 6, 1)))
    db_session.add(AcademicYear(name="c", start_date=date(2022, 1, 1), end_date=date(2022, 6, 1)))
    db_session.flush()  # several non-current years are fine

    with pytest.raises(IntegrityError), db_session.begin_nested():
        db_session.add(
            AcademicYear(
                name="d", start_date=date(2023, 1, 1), end_date=date(2023, 6, 1), is_current=True
            )
        )
        db_session.flush()


# --- close and reopen -------------------------------------------------------------------------


def test_close_and_reopen_are_audited(client: TestClient, headers: H, db_session: Session) -> None:
    create_year(client, headers[Role.ADMIN], Y1405)
    other = create_year(client, headers[Role.ADMIN], Y1404)

    closed = client.post(f"{YEARS}/{other['id']}/close", headers=headers[Role.ADMIN])
    reopened = client.post(f"{YEARS}/{other['id']}/reopen", headers=headers[Role.ADMIN])

    assert closed.json()["status"] == "closed"
    assert reopened.json()["status"] == "active"
    actions = [
        e.action
        for e in db_session.scalars(
            select(AuditLog)
            .where(AuditLog.entity_id == other["id"], AuditLog.entity_type == "academic_year")
            .order_by(AuditLog.id)
        )
    ]
    assert actions == [AuditAction.CREATE, AuditAction.LOCK, AuditAction.UNLOCK]


def test_a_closed_year_cannot_be_changed_or_deleted(client: TestClient, headers: H) -> None:
    create_year(client, headers[Role.ADMIN], Y1405)
    other = create_year(client, headers[Role.ADMIN], Y1404)
    client.post(f"{YEARS}/{other['id']}/close", headers=headers[Role.ADMIN])

    for method, path, body in [
        ("patch", f"{YEARS}/{other['id']}", {"name": "x"}),
        ("delete", f"{YEARS}/{other['id']}", None),
        (
            "post",
            f"{YEARS}/{other['id']}/terms",
            {"name": "T1", "start_date": "2025-04-01", "end_date": "2025-05-01"},
        ),
    ]:
        response = client.request(method, path, headers=headers[Role.ADMIN], json=body)
        assert response.status_code == 409, path
        assert error_code(response) == "year_closed"


@pytest.mark.parametrize("action", ["close", "reopen"])
def test_close_and_reopen_are_admin_only(client: TestClient, headers: H, action: str) -> None:
    create_year(client, headers[Role.ADMIN], Y1405)
    other = create_year(client, headers[Role.ADMIN], Y1404)

    response = client.post(f"{YEARS}/{other['id']}/{action}", headers=headers[Role.REGISTRAR])

    assert response.status_code == 403
    assert error_code(response) == "forbidden"


# --- delete -----------------------------------------------------------------------------------


def test_deleting_a_year_with_terms_is_409_has_dependents(client: TestClient, headers: H) -> None:
    create_year(client, headers[Role.ADMIN], Y1405)
    other = create_year(client, headers[Role.ADMIN], Y1404)
    client.post(
        f"{YEARS}/{other['id']}/terms",
        headers=headers[Role.ADMIN],
        json={"name": "Term 1", "start_date": "2025-03-21", "end_date": "2025-09-01"},
    )

    response = client.delete(f"{YEARS}/{other['id']}", headers=headers[Role.ADMIN])

    assert response.status_code == 409
    assert error_code(response) == "has_dependents"
    assert client.get(f"{YEARS}/{other['id']}", headers=headers[Role.ADMIN]).status_code == 200


def test_deleting_a_year_without_dependents(
    client: TestClient, headers: H, db_session: Session
) -> None:
    create_year(client, headers[Role.ADMIN], Y1405)
    other = create_year(client, headers[Role.ADMIN], Y1404)

    assert (
        client.delete(f"{YEARS}/{other['id']}", headers=headers[Role.REGISTRAR]).status_code == 204
    )
    assert client.get(f"{YEARS}/{other['id']}", headers=headers[Role.ADMIN]).status_code == 404
    assert db_session.scalar(select(func.count()).select_from(AcademicYear)) == 1


# --- rule 28: permissions and not found ------------------------------------------------------

WRITES = [
    ("post", YEARS, Y1406),
    ("patch", f"{YEARS}/{{id}}", {"name": "x"}),
    ("delete", f"{YEARS}/{{id}}", None),
    ("post", f"{YEARS}/{{id}}/set-current", None),
]


@pytest.mark.parametrize(("method", "path", "body"), WRITES)
@pytest.mark.parametrize("role", [Role.TEACHER, Role.ACCOUNTANT])
def test_writes_need_academics_manage(
    client: TestClient, headers: H, role: Role, method: str, path: str, body: Any
) -> None:
    year = create_year(client, headers[Role.ADMIN], Y1405)

    response = client.request(method, path.format(id=year["id"]), headers=headers[role], json=body)

    assert response.status_code == 403


@pytest.mark.parametrize(
    ("method", "path"),
    [("get", YEARS), ("get", f"{YEARS}/1"), ("post", YEARS), ("post", f"{YEARS}/1/close")],
)
def test_everything_needs_a_signed_in_user(client: TestClient, method: str, path: str) -> None:
    assert client.request(method, path, json=Y1405).status_code == 401


@pytest.mark.parametrize(
    ("method", "suffix", "body"),
    [
        ("get", "", None),
        ("patch", "", {"name": "x"}),
        ("delete", "", None),
        ("post", "/set-current", None),
        ("post", "/close", None),
        ("post", "/reopen", None),
        ("get", "/terms", None),
    ],
)
def test_unknown_year_is_404(
    client: TestClient, headers: H, method: str, suffix: str, body: Any
) -> None:
    response = client.request(
        method, f"{YEARS}/9999{suffix}", headers=headers[Role.ADMIN], json=body
    )

    assert response.status_code == 404
    assert error_code(response) == "not_found"
