"""/academic-years/{id}/terms (P2-02)."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.permissions import Role
from app.modules.academics.service import ensure_year_open, get_current_year, get_year
from tests.academics.helpers import (
    Y1404,
    Y1405,
    YEARS,
    create_year,
    field_codes,
)
from tests.auth.helpers import error_code

H = dict[Role, dict[str, str]]

TERM1 = {"name": "First half", "start_date": "2026-03-21", "end_date": "2026-09-22"}
TERM2 = {"name": "Second half", "start_date": "2026-09-23", "end_date": "2027-03-20"}


@pytest.fixture
def year(client: TestClient, headers: H) -> dict[str, Any]:
    return create_year(client, headers[Role.ADMIN], Y1405)


def terms_url(year: dict[str, Any]) -> str:
    return f"{YEARS}/{year['id']}/terms"


def add(client: TestClient, headers: H, year: dict[str, Any], body: dict[str, Any]) -> Any:
    return client.post(terms_url(year), headers=headers[Role.REGISTRAR], json=body)


def test_terms_are_created_in_order_and_listed(
    client: TestClient, headers: H, year: dict[str, Any]
) -> None:
    second = add(client, headers, year, TERM2).json()
    first = add(client, headers, year, {**TERM1, "sort_order": 0}).json()

    assert second["sort_order"] == 1  # default: after the last term
    assert first["sort_order"] == 0
    listed = client.get(terms_url(year), headers=headers[Role.TEACHER]).json()
    assert [t["name"] for t in listed["items"]] == ["First half", "Second half"]
    one = client.get(f"{terms_url(year)}/{first['id']}", headers=headers[Role.TEACHER]).json()
    assert one["academic_year_id"] == year["id"]


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ({**TERM1, "start_date": "2026-03-20"}, {("start_date", "outside_year")}),
        ({**TERM1, "end_date": "2027-03-21"}, {("end_date", "outside_year")}),
        (
            {**TERM1, "start_date": "2026-01-01", "end_date": "2027-04-01"},
            {("start_date", "outside_year"), ("end_date", "outside_year")},
        ),
        ({**TERM1, "end_date": "2026-03-21"}, {("end_date", "end_before_start")}),
        ({**TERM1, "name": ""}, {("name", "string_too_short")}),
        ({**TERM1, "sort_order": -1}, {("sort_order", "greater_than_equal")}),
    ],
)
def test_terms_must_lie_inside_their_year(
    client: TestClient,
    headers: H,
    year: dict[str, Any],
    body: dict[str, Any],
    expected: set[tuple[str, str]],
) -> None:
    response = add(client, headers, year, body)

    assert response.status_code == 422
    assert expected <= field_codes(response)


@pytest.mark.parametrize(
    "dates",
    [
        {"start_date": "2026-09-22", "end_date": "2026-12-01"},  # first day on TERM1's last
        {"start_date": "2026-04-01", "end_date": "2026-05-01"},  # inside TERM1
    ],
)
def test_terms_do_not_overlap(
    client: TestClient, headers: H, year: dict[str, Any], dates: dict[str, str]
) -> None:
    add(client, headers, year, TERM1)

    response = add(client, headers, year, {"name": "Other", **dates})

    assert response.status_code == 409
    assert error_code(response) == "date_overlap"


def test_term_names_are_unique_per_year_only(
    client: TestClient, headers: H, year: dict[str, Any]
) -> None:
    add(client, headers, year, TERM1)
    assert error_code(add(client, headers, year, {**TERM2, "name": "First half"})) == "duplicate"

    other = create_year(client, headers[Role.ADMIN], Y1404)
    same_name = {"name": "First half", "start_date": "2025-03-21", "end_date": "2025-09-01"}
    assert add(client, headers, other, same_name).status_code == 201


def test_update_a_term(client: TestClient, headers: H, year: dict[str, Any]) -> None:
    term = add(client, headers, year, TERM1).json()
    add(client, headers, year, TERM2)

    response = client.patch(
        f"{terms_url(year)}/{term['id']}",
        headers=headers[Role.ADMIN],
        json={"end_date": "2026-09-01"},
    )
    assert response.status_code == 200
    clash = client.patch(
        f"{terms_url(year)}/{term['id']}",
        headers=headers[Role.ADMIN],
        json={"end_date": "2026-10-01"},
    )
    assert error_code(clash) == "date_overlap"


def test_moving_the_year_cannot_leave_terms_outside(
    client: TestClient, headers: H, year: dict[str, Any]
) -> None:
    add(client, headers, year, TERM2)

    response = client.patch(
        f"{YEARS}/{year['id']}", headers=headers[Role.ADMIN], json={"end_date": "2027-01-01"}
    )

    assert response.status_code == 409
    assert error_code(response) == "terms_outside_year"


def test_delete_a_term(client: TestClient, headers: H, year: dict[str, Any]) -> None:
    term = add(client, headers, year, TERM1).json()

    assert (
        client.delete(f"{terms_url(year)}/{term['id']}", headers=headers[Role.ADMIN]).status_code
        == 204
    )
    assert (
        client.get(f"{terms_url(year)}/{term['id']}", headers=headers[Role.ADMIN]).status_code
        == 404
    )


def test_a_term_of_another_year_is_not_found(
    client: TestClient, headers: H, year: dict[str, Any]
) -> None:
    other = create_year(client, headers[Role.ADMIN], Y1404)
    term = add(
        client, headers, other, {"name": "T", "start_date": "2025-03-21", "end_date": "2025-09-01"}
    ).json()

    for method in ("get", "patch", "delete"):
        response = client.request(
            method,
            f"{terms_url(year)}/{term['id']}",
            headers=headers[Role.ADMIN],
            json={"name": "x"},
        )
        assert response.status_code == 404, method


@pytest.mark.parametrize(
    ("method", "suffix", "body"),
    [("post", "", TERM1), ("patch", "/{term}", {"name": "x"}), ("delete", "/{term}", None)],
)
def test_term_writes_need_academics_manage(
    client: TestClient, headers: H, year: dict[str, Any], method: str, suffix: str, body: Any
) -> None:
    term = add(client, headers, year, {**TERM2}).json()

    response = client.request(
        method,
        terms_url(year) + suffix.format(term=term["id"]),
        headers=headers[Role.TEACHER],
        json=body,
    )

    assert response.status_code == 403


# --- helpers for later modules ----------------------------------------------------------------


def test_service_helpers(client: TestClient, headers: H, db_session: Session) -> None:
    from app.core.errors import Conflict, NotFound

    assert get_current_year(db_session) is None
    year = create_year(client, headers[Role.ADMIN], Y1405)
    other = create_year(client, headers[Role.ADMIN], Y1404)
    client.post(f"{YEARS}/{other['id']}/close", headers=headers[Role.ADMIN])

    current = get_current_year(db_session)
    assert current is not None and current.id == year["id"]
    ensure_year_open(current)  # no error
    with pytest.raises(Conflict) as excinfo:
        ensure_year_open(get_year(db_session, other["id"]))
    assert excinfo.value.code == "year_closed"
    with pytest.raises(NotFound):
        get_year(db_session, 9999)
