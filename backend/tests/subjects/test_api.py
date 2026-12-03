"""/subjects and /grade-levels/{id}/subjects (P2-04)."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import AuditAction, AuditLog
from app.core.permissions import Role
from app.modules.subjects.models import GradeSubject
from tests.academics.helpers import field_codes
from tests.auth.helpers import error_code

H = dict[Role, dict[str, str]]
SUBJECTS = "/api/v1/subjects"
GRADES = "/api/v1/grade-levels"


def add_subject(client: TestClient, headers: H, name: str, code: str) -> dict[str, Any]:
    response = client.post(
        SUBJECTS, headers=headers[Role.REGISTRAR], json={"name": name, "code": code}
    )
    assert response.status_code == 201, response.text
    result: dict[str, Any] = response.json()
    return result


@pytest.fixture
def grade(client: TestClient, headers: H) -> dict[str, Any]:
    result: dict[str, Any] = client.post(
        GRADES, headers=headers[Role.ADMIN], json={"name": "Grade 7", "level_number": 7}
    ).json()
    return result


@pytest.fixture
def subjects(client: TestClient, headers: H) -> dict[str, dict[str, Any]]:
    return {
        code: add_subject(client, headers, name, code)
        for name, code in [("Mathematics", "MATH"), ("Dari", "DARI"), ("Pashto", "PASHTO")]
    }


def curriculum_url(grade: dict[str, Any]) -> str:
    return f"{GRADES}/{grade['id']}/subjects"


# --- subjects ---------------------------------------------------------------------------------


def test_create_read_and_list_subjects(client: TestClient, headers: H, db_session: Session) -> None:
    created = add_subject(client, headers, " Physics ", "phy-1")
    add_subject(client, headers, "Biology", "BIO")
    add_subject(client, headers, "Chemistry", "CHEM")

    assert (created["name"], created["code"], created["is_active"]) == ("Physics", "PHY-1", True)
    assert (
        client.get(f"{SUBJECTS}/{created['id']}", headers=headers[Role.TEACHER]).json() == created
    )

    def codes(**params: Any) -> list[str]:
        body = client.get(SUBJECTS, headers=headers[Role.ACCOUNTANT], params=params).json()
        return [s["code"] for s in body["items"]]

    assert codes() == ["BIO", "CHEM", "PHY-1"]  # by name
    assert codes(sort="-code") == ["PHY-1", "CHEM", "BIO"]
    assert codes(q="chem") == ["CHEM"]
    assert codes(q="phy-") == ["PHY-1"]
    assert codes(q="%") == []
    entry = db_session.scalars(
        select(AuditLog).where(
            AuditLog.entity_type == "subject", AuditLog.entity_id == created["id"]
        )
    ).one()
    assert entry.action == AuditAction.CREATE


@pytest.mark.parametrize("code", ["math", "Math", "MATH", " math "])
def test_subject_codes_are_unique_regardless_of_case(
    client: TestClient, headers: H, code: str
) -> None:
    add_subject(client, headers, "Mathematics", "Math")

    response = client.post(
        SUBJECTS, headers=headers[Role.ADMIN], json={"name": "Maths", "code": code}
    )

    assert response.status_code == 409
    assert error_code(response) == "duplicate"
    assert response.json()["error"]["details"]["field"] == "code"


def test_codes_in_other_scripts_are_accepted(client: TestClient, headers: H) -> None:
    assert add_subject(client, headers, "ریاضی", "ریاضی")["code"] == "ریاضی"


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ({"name": "Maths", "code": "MA TH"}, ("code", "string_pattern_mismatch")),
        ({"name": "Maths", "code": "M" * 21}, ("code", "string_too_long")),
        ({"name": "Maths", "code": ""}, ("code", "string_too_short")),
        ({"name": "", "code": "M"}, ("name", "string_too_short")),
        ({"name": "Maths", "code": "M", "is_active": False}, ("is_active", "extra_forbidden")),
    ],
)
def test_subject_validation(
    client: TestClient, headers: H, body: dict[str, Any], expected: tuple[str, str]
) -> None:
    response = client.post(SUBJECTS, headers=headers[Role.ADMIN], json=body)

    assert response.status_code == 422
    assert expected in field_codes(response)


def test_update_a_subject(client: TestClient, headers: H, db_session: Session) -> None:
    math = add_subject(client, headers, "Mathematics", "MATH")
    add_subject(client, headers, "Dari", "DARI")
    url = f"{SUBJECTS}/{math['id']}"

    renamed = client.patch(
        url, headers=headers[Role.ADMIN], json={"name": "Maths", "code": "maths"}
    )
    assert (renamed.json()["name"], renamed.json()["code"]) == ("Maths", "MATHS")
    assert (
        error_code(client.patch(url, headers=headers[Role.ADMIN], json={"code": "dari"}))
        == "duplicate"
    )
    assert client.patch(url, headers=headers[Role.ADMIN], json={"code": "Maths"}).status_code == 200
    assert field_codes(client.patch(url, headers=headers[Role.ADMIN], json={"name": None})) == {
        ("name", "required")
    }
    entry = db_session.scalars(
        select(AuditLog).where(
            AuditLog.entity_type == "subject", AuditLog.action == AuditAction.UPDATE
        )
    ).one()
    assert entry.changes == {"name": ["Mathematics", "Maths"], "code": ["MATH", "MATHS"]}


def test_deactivate_and_activate(client: TestClient, headers: H) -> None:
    math = add_subject(client, headers, "Mathematics", "MATH")
    url = f"{SUBJECTS}/{math['id']}"

    assert (
        client.post(f"{url}/deactivate", headers=headers[Role.ADMIN]).json()["is_active"] is False
    )
    assert (
        client.post(f"{url}/deactivate", headers=headers[Role.ADMIN]).json()["is_active"] is False
    )
    listed = client.get(SUBJECTS, headers=headers[Role.TEACHER], params={"is_active": False}).json()
    assert [s["code"] for s in listed["items"]] == ["MATH"]
    assert client.post(f"{url}/activate", headers=headers[Role.ADMIN]).json()["is_active"] is True


def test_an_unused_subject_can_be_deleted(client: TestClient, headers: H) -> None:
    math = add_subject(client, headers, "Mathematics", "MATH")

    assert client.delete(f"{SUBJECTS}/{math['id']}", headers=headers[Role.ADMIN]).status_code == 204
    assert client.get(f"{SUBJECTS}/{math['id']}", headers=headers[Role.ADMIN]).status_code == 404


def test_a_subject_in_a_curriculum_is_deactivated_not_deleted(
    client: TestClient, headers: H, grade: dict[str, Any], subjects: dict[str, dict[str, Any]]
) -> None:
    math = subjects["MATH"]
    client.put(
        curriculum_url(grade),
        headers=headers[Role.ADMIN],
        json=[{"subject_id": math["id"], "sort_order": 1}],
    )

    response = client.delete(f"{SUBJECTS}/{math['id']}", headers=headers[Role.ADMIN])

    assert response.status_code == 409
    assert error_code(response) == "has_dependents"
    client.post(f"{SUBJECTS}/{math['id']}/deactivate", headers=headers[Role.ADMIN])
    kept = client.get(curriculum_url(grade), headers=headers[Role.ADMIN]).json()["items"]
    assert [(i["subject_code"], i["subject_is_active"]) for i in kept] == [("MATH", False)]
    deleting_grade = client.delete(f"{GRADES}/{grade['id']}", headers=headers[Role.ADMIN])
    assert error_code(deleting_grade) == "has_dependents"


# --- curriculum -------------------------------------------------------------------------------


def test_put_replaces_the_curriculum_and_returns_it_in_sort_order(
    client: TestClient,
    headers: H,
    grade: dict[str, Any],
    subjects: dict[str, dict[str, Any]],
    db_session: Session,
) -> None:
    ids = {code: s["id"] for code, s in subjects.items()}
    assert client.get(curriculum_url(grade), headers=headers[Role.TEACHER]).json()["items"] == []

    first = client.put(
        curriculum_url(grade),
        headers=headers[Role.REGISTRAR],
        json=[
            {"subject_id": ids["PASHTO"], "sort_order": 3, "counts_in_total": False},
            {"subject_id": ids["MATH"], "sort_order": 1},
            {"subject_id": ids["DARI"], "sort_order": 2},
        ],
    )
    assert first.status_code == 200
    assert [(i["subject_code"], i["sort_order"], i["counts_in_total"]) for i in first.json()] == [
        ("MATH", 1, True),
        ("DARI", 2, True),
        ("PASHTO", 3, False),
    ]
    assert first.json()[0] == {
        "subject_id": ids["MATH"],
        "subject_code": "MATH",
        "subject_name": "Mathematics",
        "subject_is_active": True,
        "sort_order": 1,
        "counts_in_total": True,
    }
    math_row = (
        db_session.scalars(select(GradeSubject).where(GradeSubject.subject_id == ids["MATH"]))
        .one()
        .id
    )

    second = client.put(
        curriculum_url(grade),
        headers=headers[Role.REGISTRAR],
        json=[
            {"subject_id": ids["DARI"], "sort_order": 1},
            {"subject_id": ids["MATH"], "sort_order": 2},
        ],
    )
    assert [i["subject_code"] for i in second.json()] == ["DARI", "MATH"]
    listed = client.get(curriculum_url(grade), headers=headers[Role.TEACHER]).json()
    assert [i["subject_code"] for i in listed["items"]] == ["DARI", "MATH"]
    assert listed["total"] == 2
    # A subject that stays keeps its row.
    assert (
        db_session.scalars(select(GradeSubject).where(GradeSubject.subject_id == ids["MATH"]))
        .one()
        .id
        == math_row
    )

    entries = db_session.scalars(
        select(AuditLog).where(
            AuditLog.entity_type == "grade_level", AuditLog.action == AuditAction.UPDATE
        )
    ).all()
    assert len(entries) == 2
    assert entries[1].changes == {
        "subjects": [
            [
                {"code": "MATH", "sort_order": 1, "counts_in_total": True},
                {"code": "DARI", "sort_order": 2, "counts_in_total": True},
                {"code": "PASHTO", "sort_order": 3, "counts_in_total": False},
            ],
            [
                {"code": "DARI", "sort_order": 1, "counts_in_total": True},
                {"code": "MATH", "sort_order": 2, "counts_in_total": True},
            ],
        ]
    }


def test_the_same_list_twice_records_one_change_and_an_empty_list_clears(
    client: TestClient,
    headers: H,
    grade: dict[str, Any],
    subjects: dict[str, dict[str, Any]],
    db_session: Session,
) -> None:
    body = [{"subject_id": subjects["MATH"]["id"], "sort_order": 1}]
    client.put(curriculum_url(grade), headers=headers[Role.ADMIN], json=body)
    client.put(curriculum_url(grade), headers=headers[Role.ADMIN], json=body)

    assert client.put(curriculum_url(grade), headers=headers[Role.ADMIN], json=[]).json() == []
    entries = db_session.scalars(
        select(AuditLog).where(AuditLog.entity_type == "grade_level")
    ).all()
    assert [e.action for e in entries] == [
        AuditAction.CREATE,
        AuditAction.UPDATE,
        AuditAction.UPDATE,
    ]


@pytest.mark.parametrize(
    ("items", "expected"),
    [
        (
            [{"subject_id": "MATH", "sort_order": 1}, {"subject_id": "MATH", "sort_order": 2}],
            {("1.subject_id", "duplicate")},
        ),
        ([{"subject_id": "PASHTO", "sort_order": 1}], {("0.subject_id", "inactive")}),
        ([{"subject_id": 9999, "sort_order": 1}], {("0.subject_id", "not_found")}),
        (
            [
                {"subject_id": "DARI", "sort_order": 1},
                {"subject_id": "PASHTO", "sort_order": 2},
                {"subject_id": 9999, "sort_order": 3},
            ],
            {("1.subject_id", "inactive"), ("2.subject_id", "not_found")},
        ),
        ([{"subject_id": "MATH", "sort_order": -1}], {("0.sort_order", "greater_than_equal")}),
        ([{"subject_id": "MATH"}], {("0.sort_order", "missing")}),
        (
            [{"subject_id": "MATH", "sort_order": 1, "teacher": 1}],
            {("0.teacher", "extra_forbidden")},
        ),
    ],
)
def test_put_is_atomic_and_rejects_duplicate_inactive_and_unknown_subjects(
    client: TestClient,
    headers: H,
    grade: dict[str, Any],
    subjects: dict[str, dict[str, Any]],
    items: list[dict[str, Any]],
    expected: set[tuple[str, str]],
) -> None:
    client.post(f"{SUBJECTS}/{subjects['PASHTO']['id']}/deactivate", headers=headers[Role.ADMIN])
    existing = [{"subject_id": subjects["DARI"]["id"], "sort_order": 5}]
    client.put(curriculum_url(grade), headers=headers[Role.ADMIN], json=existing)
    body = [
        {**item, "subject_id": subjects[item["subject_id"]]["id"]}
        if isinstance(item["subject_id"], str)
        else item
        for item in items
    ]

    response = client.put(curriculum_url(grade), headers=headers[Role.ADMIN], json=body)

    assert response.status_code == 422
    assert field_codes(response) == expected
    unchanged = client.get(curriculum_url(grade), headers=headers[Role.ADMIN]).json()["items"]
    assert [(i["subject_code"], i["sort_order"]) for i in unchanged] == [("DARI", 5)]


def test_put_needs_a_list(client: TestClient, headers: H, grade: dict[str, Any]) -> None:
    response = client.put(
        curriculum_url(grade), headers=headers[Role.ADMIN], json={"subject_id": 1}
    )

    assert response.status_code == 422


# --- rule 28 ----------------------------------------------------------------------------------


@pytest.mark.parametrize("role", [Role.TEACHER, Role.ACCOUNTANT])
def test_writes_need_academics_manage(
    client: TestClient,
    headers: H,
    role: Role,
    grade: dict[str, Any],
    subjects: dict[str, dict[str, Any]],
) -> None:
    url = f"{SUBJECTS}/{subjects['MATH']['id']}"

    assert (
        client.post(SUBJECTS, headers=headers[role], json={"name": "X", "code": "X"}).status_code
        == 403
    )
    assert client.patch(url, headers=headers[role], json={"name": "X"}).status_code == 403
    assert client.post(f"{url}/deactivate", headers=headers[role]).status_code == 403
    assert client.post(f"{url}/activate", headers=headers[role]).status_code == 403
    assert client.delete(url, headers=headers[role]).status_code == 403
    assert client.put(curriculum_url(grade), headers=headers[role], json=[]).status_code == 403
    assert client.get(url, headers=headers[role]).status_code == 200
    assert client.get(curriculum_url(grade), headers=headers[role]).status_code == 200


@pytest.mark.parametrize(
    ("method", "path"),
    [("get", SUBJECTS), ("get", f"{GRADES}/1/subjects"), ("put", f"{GRADES}/1/subjects")],
)
def test_signed_out_is_401(client: TestClient, method: str, path: str) -> None:
    assert client.request(method, path, json=[]).status_code == 401


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("get", f"{SUBJECTS}/9999", None),
        ("patch", f"{SUBJECTS}/9999", {"name": "x"}),
        ("post", f"{SUBJECTS}/9999/activate", None),
        ("post", f"{SUBJECTS}/9999/deactivate", None),
        ("delete", f"{SUBJECTS}/9999", None),
        ("get", f"{GRADES}/9999/subjects", None),
        ("put", f"{GRADES}/9999/subjects", []),
    ],
)
def test_unknown_ids_are_404(
    client: TestClient, headers: H, method: str, path: str, body: Any
) -> None:
    response = client.request(method, path, headers=headers[Role.ADMIN], json=body)

    assert response.status_code == 404
    assert error_code(response) == "not_found"
