"""Guardians of students, /guardians and siblings (P3-01)."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.audit import AuditLog
from app.core.permissions import Role
from app.modules.students.models import Guardian, GuardianRelation, StudentGuardian
from tests.academics.helpers import field_codes
from tests.auth.helpers import error_code
from tests.students.helpers import GUARDIANS, STUDENTS, admit, guardian_body, student_body

H = dict[Role, dict[str, str]]


def primaries(student: dict[str, Any]) -> list[str]:
    return [g["full_name"] for g in student["guardians"] if g["is_primary"]]


def link(client: TestClient, headers: H, student: dict[str, Any], **body: Any) -> Any:
    return client.post(
        f"{STUDENTS}/{student['id']}/guardians", headers=headers[Role.REGISTRAR], json=body
    )


# --- guardians on admission -------------------------------------------------------------------


def test_admit_with_guardians_the_first_is_primary(client: TestClient, headers: H) -> None:
    student = admit(
        client,
        headers[Role.REGISTRAR],
        guardians=[
            {"guardian": guardian_body(), "relation": "father"},
            {
                "guardian": guardian_body(full_name="فاطمه", phone="۰۷۸۸ ۰۰۰ ۱۱۱"),
                "relation": "mother",
            },
        ],
    )

    assert [g["full_name"] for g in student["guardians"]] == ["محمود کریمی", "فاطمه"]
    assert primaries(student) == ["محمود کریمی"]
    assert student["guardians"][1]["phone"] == "0788 000 111"


def test_admit_with_a_marked_primary(client: TestClient, headers: H) -> None:
    student = admit(
        client,
        headers[Role.REGISTRAR],
        guardians=[
            {"guardian": guardian_body(), "relation": "father"},
            {
                "guardian": guardian_body(full_name="فاطمه"),
                "relation": "mother",
                "is_primary": True,
            },
        ],
    )

    assert primaries(student) == ["فاطمه"]


@pytest.mark.parametrize(
    ("guardians", "expected"),
    [
        (
            [
                {"guardian": guardian_body(), "relation": "father", "is_primary": True},
                {"guardian": guardian_body(), "relation": "mother", "is_primary": True},
            ],
            ("guardians", "multiple_primary"),
        ),
        ([{"relation": "father"}], ("guardians.0", "guardian_required")),
        (
            [{"guardian_id": 1, "guardian": guardian_body(), "relation": "father"}],
            ("guardians.0", "guardian_required"),
        ),
        ([{"guardian_id": 9999, "relation": "father"}], ("guardians.0.guardian_id", "not_found")),
        (
            [{"guardian": guardian_body(phone="12"), "relation": "father"}],
            ("guardians.0.guardian.phone", "too_short"),
        ),
        ([{"guardian": guardian_body(), "relation": "cousin"}], ("guardians.0.relation", "enum")),
    ],
)
def test_admission_is_refused_whole_for_bad_guardians(
    client: TestClient,
    headers: H,
    db_session: Session,
    guardians: list[dict[str, Any]],
    expected: tuple[str, str],
) -> None:
    response = client.post(
        STUDENTS, headers=headers[Role.REGISTRAR], json=student_body(guardians=guardians)
    )

    assert response.status_code == 422
    assert expected in field_codes(response)
    assert client.get(STUDENTS, headers=headers[Role.REGISTRAR]).json()["total"] == 0
    assert db_session.scalar(select(func.count()).select_from(Guardian)) == 0


# --- exactly one primary ----------------------------------------------------------------------


def test_the_first_linked_guardian_becomes_primary(client: TestClient, headers: H) -> None:
    student = admit(client, headers[Role.REGISTRAR])

    first = link(
        client, headers, student, guardian=guardian_body(), relation="father", is_primary=False
    )
    second = link(
        client, headers, student, guardian=guardian_body(full_name="فاطمه"), relation="mother"
    )

    assert first.status_code == second.status_code == 201
    assert primaries(first.json()) == ["محمود کریمی"]
    assert primaries(second.json()) == ["محمود کریمی"]


def test_changing_the_primary_is_atomic(
    client: TestClient, headers: H, db_session: Session
) -> None:
    student = admit(
        client,
        headers[Role.REGISTRAR],
        guardians=[
            {"guardian": guardian_body(), "relation": "father"},
            {"guardian": guardian_body(full_name="فاطمه"), "relation": "mother"},
            {"guardian": guardian_body(full_name="کاکا"), "relation": "uncle"},
        ],
    )
    mother = student["guardians"][1]["guardian_id"]
    uncle = student["guardians"][2]["guardian_id"]
    url = f"{STUDENTS}/{student['id']}/guardians"

    made = client.patch(
        f"{url}/{mother}", headers=headers[Role.REGISTRAR], json={"is_primary": True}
    )
    assert primaries(made.json()) == ["فاطمه"]
    linked_uncle = link(
        client,
        headers,
        student,
        guardian=guardian_body(full_name="پدرکلان"),
        relation="grandfather",
        is_primary=True,
    )
    assert primaries(linked_uncle.json()) == ["پدرکلان"]

    # Unsetting the primary directly is refused: make another one primary instead.
    grandfather = linked_uncle.json()["guardians"][3]["guardian_id"]
    refused = client.patch(
        f"{url}/{grandfather}", headers=headers[Role.REGISTRAR], json={"is_primary": False}
    )
    assert refused.status_code == 409
    assert error_code(refused) == "primary_required"

    # Removing the primary promotes the next guardian (the father, linked first).
    removed = client.delete(f"{url}/{grandfather}", headers=headers[Role.REGISTRAR])
    assert primaries(removed.json()) == ["محمود کریمی"]
    client.delete(
        f"{url}/{student['guardians'][0]['guardian_id']}", headers=headers[Role.REGISTRAR]
    )
    client.delete(f"{url}/{uncle}", headers=headers[Role.REGISTRAR])
    last = client.get(f"{STUDENTS}/{student['id']}", headers=headers[Role.REGISTRAR]).json()
    assert primaries(last) == ["فاطمه"]
    final = client.delete(f"{url}/{mother}", headers=headers[Role.REGISTRAR]).json()
    assert final["guardians"] == []

    counts = db_session.execute(
        select(StudentGuardian.student_id, func.count())
        .where(StudentGuardian.is_primary.is_(True))
        .group_by(StudentGuardian.student_id)
    ).all()
    assert all(count == 1 for _, count in counts)


def test_the_database_allows_one_primary_per_student(
    client: TestClient, headers: H, db_session: Session
) -> None:
    student = admit(
        client,
        headers[Role.REGISTRAR],
        guardians=[{"guardian": guardian_body(), "relation": "father"}],
    )
    other = Guardian(full_name="x", phone="000")
    db_session.add(other)
    db_session.flush()

    with pytest.raises(IntegrityError), db_session.begin_nested():
        db_session.add(
            StudentGuardian(
                student_id=student["id"],
                guardian_id=other.id,
                relation=GuardianRelation.OTHER,
                is_primary=True,
            )
        )
        db_session.flush()


# --- linking existing guardians and siblings --------------------------------------------------


def test_linking_an_existing_guardian_makes_siblings(client: TestClient, headers: H) -> None:
    w = headers[Role.REGISTRAR]
    ali = admit(
        client, w, first_name="علی", guardians=[{"guardian": guardian_body(), "relation": "father"}]
    )
    zahra = admit(client, w, first_name="زهرا", gender="female")
    other = admit(
        client,
        w,
        first_name="ناصر",
        guardians=[
            {"guardian": guardian_body(full_name="دیگر", phone="0711"), "relation": "father"}
        ],
    )

    found = client.get(GUARDIANS, headers=w, params={"phone": "۱۱۱"}).json()
    assert [g["full_name"] for g in found["items"]] == ["محمود کریمی"]
    assert [s["first_name"] for s in found["items"][0]["students"]] == ["علی"]
    guardian_id = found["items"][0]["id"]

    response = link(client, headers, zahra, guardian_id=guardian_id, relation="father")
    assert response.status_code == 201

    def siblings(student: dict[str, Any]) -> list[str]:
        body = client.get(f"{STUDENTS}/{student['id']}/siblings", headers=w).json()
        return [s["first_name"] for s in body["items"]]

    assert siblings(ali) == ["زهرا"]
    assert siblings(zahra) == ["علی"]
    assert siblings(other) == []


def test_a_guardian_cannot_be_linked_twice(client: TestClient, headers: H) -> None:
    student = admit(
        client,
        headers[Role.REGISTRAR],
        guardians=[{"guardian": guardian_body(), "relation": "father"}],
    )
    guardian_id = student["guardians"][0]["guardian_id"]

    response = link(client, headers, student, guardian_id=guardian_id, relation="uncle")

    assert response.status_code == 409
    assert error_code(response) == "duplicate"


def test_editing_a_guardian_changes_it_for_every_sibling(
    client: TestClient, headers: H, db_session: Session
) -> None:
    w = headers[Role.REGISTRAR]
    ali = admit(client, w, guardians=[{"guardian": guardian_body(), "relation": "father"}])
    guardian_id = ali["guardians"][0]["guardian_id"]
    zahra = admit(
        client, w, first_name="زهرا", guardians=[{"guardian_id": guardian_id, "relation": "father"}]
    )

    client.patch(
        f"{STUDENTS}/{ali['id']}/guardians/{guardian_id}",
        headers=w,
        json={"phone": "۰۷۷۷ ۰۰۰ ۰۰۰", "relation": "uncle"},
    )

    seen_by_zahra = client.get(f"{STUDENTS}/{zahra['id']}", headers=w).json()["guardians"][0]
    assert seen_by_zahra["phone"] == "0777 000 000"
    assert seen_by_zahra["relation"] == "father"  # the relation belongs to each link
    audited = {
        e.entity_type
        for e in db_session.scalars(select(AuditLog).where(AuditLog.summary.contains("guardian")))
    }
    assert "guardian" in audited


def test_unlinking_deletes_a_guardian_left_without_students(
    client: TestClient, headers: H, db_session: Session
) -> None:
    w = headers[Role.REGISTRAR]
    ali = admit(client, w, guardians=[{"guardian": guardian_body(), "relation": "father"}])
    shared = ali["guardians"][0]["guardian_id"]
    zahra = admit(
        client, w, first_name="زهرا", guardians=[{"guardian_id": shared, "relation": "father"}]
    )

    client.delete(f"{STUDENTS}/{ali['id']}/guardians/{shared}", headers=w)
    assert db_session.get(Guardian, shared) is not None  # Zahra still has them
    client.delete(f"{STUDENTS}/{zahra['id']}/guardians/{shared}", headers=w)
    db_session.expire_all()
    assert db_session.get(Guardian, shared) is None


def test_deleting_a_student_keeps_shared_guardians(
    client: TestClient, headers: H, db_session: Session
) -> None:
    w = headers[Role.REGISTRAR]
    ali = admit(
        client,
        w,
        guardians=[
            {"guardian": guardian_body(), "relation": "father"},
            {"guardian": guardian_body(full_name="تنها"), "relation": "uncle"},
        ],
    )
    shared, only_ali = (g["guardian_id"] for g in ali["guardians"])
    admit(client, w, first_name="زهرا", guardians=[{"guardian_id": shared, "relation": "father"}])

    assert client.delete(f"{STUDENTS}/{ali['id']}", headers=headers[Role.ADMIN]).status_code == 204

    db_session.expire_all()
    assert db_session.get(Guardian, shared) is not None
    assert db_session.get(Guardian, only_ali) is None


def test_guardian_list_and_validation(client: TestClient, headers: H) -> None:
    student = admit(
        client,
        headers[Role.REGISTRAR],
        guardians=[{"guardian": guardian_body(), "relation": "father"}],
    )
    url = f"{STUDENTS}/{student['id']}/guardians"

    listed = client.get(url, headers=headers[Role.ACCOUNTANT]).json()
    assert [g["full_name"] for g in listed["items"]] == ["محمود کریمی"]
    assert listed["total"] == 1
    bad = client.patch(
        f"{url}/{student['guardians'][0]['guardian_id']}",
        headers=headers[Role.REGISTRAR],
        json={"full_name": None},
    )
    assert field_codes(bad) == {("full_name", "required")}
    assert (
        client.patch(
            f"{url}/9999", headers=headers[Role.REGISTRAR], json={"relation": "uncle"}
        ).status_code
        == 404
    )
    assert client.delete(f"{url}/9999", headers=headers[Role.REGISTRAR]).status_code == 404
    assert (
        client.get(GUARDIANS, headers=headers[Role.REGISTRAR], params={"phone": "12"}).status_code
        == 422
    )


@pytest.mark.parametrize("role", [Role.ACCOUNTANT, Role.TEACHER])
def test_guardian_writes_need_students_write(client: TestClient, headers: H, role: Role) -> None:
    student = admit(
        client,
        headers[Role.REGISTRAR],
        guardians=[{"guardian": guardian_body(), "relation": "father"}],
    )
    url = f"{STUDENTS}/{student['id']}/guardians"
    guardian_id = student["guardians"][0]["guardian_id"]

    assert (
        client.post(
            url, headers=headers[role], json={"guardian": guardian_body(), "relation": "uncle"}
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"{url}/{guardian_id}", headers=headers[role], json={"relation": "uncle"}
        ).status_code
        == 403
    )
    assert client.delete(f"{url}/{guardian_id}", headers=headers[role]).status_code == 403


def test_teachers_cannot_search_guardians(client: TestClient, headers: H) -> None:
    assert (
        client.get(GUARDIANS, headers=headers[Role.TEACHER], params={"phone": "0700"}).status_code
        == 403
    )
    assert client.get(GUARDIANS, params={"phone": "0700"}).status_code == 401
