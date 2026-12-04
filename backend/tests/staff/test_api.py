"""/staff (P4-01)."""

import io
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.audit import AuditAction, AuditLog
from app.core.permissions import Role
from app.modules.staff.models import Staff, StaffGender, StaffType
from app.modules.users.models import User
from tests.academics.helpers import field_codes
from tests.auth.helpers import error_code, login

H = dict[Role, dict[str, str]]
STAFF = "/api/v1/staff"


def body(**overrides: Any) -> dict[str, Any]:
    return {
        "first_name": "Karim",
        "last_name": "Rahimi",
        "gender": "male",
        "staff_type": "teacher",
        **overrides,
    }


def add(client: TestClient, headers: dict[str, str], **overrides: Any) -> dict[str, Any]:
    response = client.post(STAFF, headers=headers, json=body(**overrides))
    assert response.status_code == 201, response.text
    result: dict[str, Any] = response.json()
    return result


def png() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (900, 600), (10, 120, 30)).save(out, format="PNG")
    return out.getvalue()


# --- create, read, list -----------------------------------------------------------------------


def test_add_a_staff_member(client: TestClient, headers: H, db_session: Session) -> None:
    created = add(
        client,
        headers[Role.ADMIN],
        phone="۰۷۰۰ ۱۲۳ ۴۵۶",
        qualification="BSc Mathematics",
        hire_date="2020-03-21",
        base_salary=15000,
    )

    assert created["staff_no"] == "S-0001"  # default format S-{seq:04d}
    assert (created["status"], created["phone"], created["base_salary"]) == (
        "active",
        "0700 123 456",
        15000,
    )
    assert created["user"] is None and created["photo_url"] is None
    entry = db_session.scalars(select(AuditLog).where(AuditLog.entity_type == "staff")).one()
    assert entry.action == AuditAction.CREATE
    assert entry.changes is not None and entry.changes["base_salary"] == [None, 15000]


def test_a_caller_without_read_salary_never_sees_the_salary(
    client: TestClient, headers: H, db_session: Session
) -> None:
    member = add(client, headers[Role.ADMIN], base_salary=20000)

    for role in (Role.REGISTRAR,):
        one = client.get(f"{STAFF}/{member['id']}", headers=headers[role]).json()
        listed = client.get(STAFF, headers=headers[role]).json()["items"]
        assert "base_salary" not in one
        assert all("base_salary" not in s for s in listed)
    for role in (Role.ADMIN, Role.ACCOUNTANT):
        assert (
            client.get(f"{STAFF}/{member['id']}", headers=headers[role]).json()["base_salary"]
            == 20000
        )
        assert client.get(STAFF, headers=headers[role]).json()["items"][0]["base_salary"] == 20000


def test_a_caller_without_read_salary_cannot_set_it(
    client: TestClient, headers: H, db_session: Session
) -> None:
    registrar = headers[Role.REGISTRAR]

    refused = client.post(STAFF, headers=registrar, json=body(base_salary=99999))
    created = add(client, registrar)  # without the field: fine, salary 0
    changed = client.patch(f"{STAFF}/{created['id']}", headers=registrar, json={"base_salary": 1})
    allowed = client.patch(f"{STAFF}/{created['id']}", headers=registrar, json={"phone": "0700"})

    assert refused.status_code == 403
    assert refused.json()["error"]["details"]["field"] == "base_salary"
    assert changed.status_code == 403
    assert allowed.status_code == 200 and "base_salary" not in allowed.json()
    stored = db_session.get(Staff, created["id"])
    assert stored is not None and stored.base_salary == 0
    # The registrar's own audit records do not carry the salary either.
    for entry in db_session.scalars(select(AuditLog).where(AuditLog.entity_type == "staff")):
        assert "base_salary" not in (entry.changes or {})


def test_search_filters_and_sort(client: TestClient, headers: H) -> None:
    admin = headers[Role.ADMIN]
    add(client, admin, first_name="علي", staff_no="T-2", phone="0799 555 000")
    add(client, admin, first_name="Bashir", staff_type="support", staff_no="T-1")
    add(
        client,
        admin,
        first_name="Zarghona",
        gender="female",
        staff_type="administrative",
        staff_no="T-3",
    )

    def numbers(**params: Any) -> list[str]:
        return [
            s["staff_no"] for s in client.get(STAFF, headers=admin, params=params).json()["items"]
        ]

    assert numbers(q="علی") == ["T-2"]  # ي and ی match
    assert numbers(q="۵۵۵") == ["T-2"]  # Persian digits find the phone
    assert numbers(staff_type="support") == ["T-1"]
    assert numbers(sort="staff_no") == ["T-1", "T-2", "T-3"]
    assert numbers(sort="-staff_no") == ["T-3", "T-2", "T-1"]


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({"first_name": ""}, ("first_name", "string_too_short")),
        ({"gender": "other"}, ("gender", "enum")),
        ({"staff_type": "cook"}, ("staff_type", "enum")),
        ({"email": "not-an-email"}, ("email", "string_pattern_mismatch")),
        ({"hire_date": "2099-01-01"}, ("hire_date", "in_future")),
        ({"base_salary": -5}, ("base_salary", "greater_than_equal")),
        ({"base_salary": 10.5}, ("base_salary", "int_from_float")),
        ({"status": "left"}, ("status", "extra_forbidden")),
    ],
)
def test_validation(
    client: TestClient, headers: H, change: dict[str, Any], expected: tuple[str, str]
) -> None:
    response = client.post(STAFF, headers=headers[Role.ADMIN], json=body(**change))

    assert response.status_code == 422
    assert expected in field_codes(response)


def test_staff_numbers_are_unique(client: TestClient, headers: H) -> None:
    add(client, headers[Role.ADMIN], staff_no="S-0001")
    generated = add(client, headers[Role.ADMIN])  # S-0001 is taken, so it is skipped

    assert generated["staff_no"] == "S-0002"
    duplicate = client.post(STAFF, headers=headers[Role.ADMIN], json=body(staff_no="S-0002"))
    assert error_code(duplicate) == "duplicate"
    renamed = client.patch(
        f"{STAFF}/{generated['id']}", headers=headers[Role.ADMIN], json={"staff_no": "S-0001"}
    )
    assert error_code(renamed) == "duplicate"
    cleared = client.patch(
        f"{STAFF}/{generated['id']}", headers=headers[Role.ADMIN], json={"first_name": None}
    )
    assert field_codes(cleared) == {("first_name", "required")}


# --- status and user account ------------------------------------------------------------------


def test_a_user_account_links_to_at_most_one_staff_record(
    client: TestClient, headers: H, db_session: Session
) -> None:
    member = add(client, headers[Role.ADMIN], email="karim@example.org")
    url = f"{STAFF}/{member['id']}/user"

    created = client.post(
        url, headers=headers[Role.ADMIN], json={"username": "karim", "roles": ["teacher"]}
    )

    assert created.status_code == 201
    assert created.json()["user"]["full_name"] == "Karim Rahimi"
    assert created.json()["user"]["email"] == "karim@example.org"
    assert created.json()["temporary_password"]
    assert login(client, "karim", created.json()["temporary_password"]).status_code == 200
    linked = client.get(f"{STAFF}/{member['id']}", headers=headers[Role.REGISTRAR]).json()["user"]
    assert (linked["username"], linked["is_active"]) == ("karim", True)

    again = client.post(
        url, headers=headers[Role.ADMIN], json={"username": "karim2", "roles": ["teacher"]}
    )
    assert again.status_code == 409 and error_code(again) == "already_linked"
    other = add(client, headers[Role.ADMIN], first_name="Other")
    taken = client.post(
        f"{STAFF}/{other['id']}/user",
        headers=headers[Role.ADMIN],
        json={"username": "karim", "roles": ["teacher"]},
    )
    assert error_code(taken) == "duplicate"

    # The database refuses a second staff record for the same user.
    user = db_session.scalars(select(User).where(User.username == "karim")).one()
    with pytest.raises(IntegrityError), db_session.begin_nested():
        db_session.add(
            Staff(
                staff_no="X",
                first_name="x",
                gender=StaffGender.MALE,
                staff_type=StaffType.SUPPORT,
                user_id=user.id,
                search_text="x",
            )
        )
        db_session.flush()


def test_unlink_a_user(client: TestClient, headers: H, db_session: Session) -> None:
    member = add(client, headers[Role.ADMIN])
    client.post(
        f"{STAFF}/{member['id']}/user",
        headers=headers[Role.ADMIN],
        json={"username": "karim", "roles": ["teacher"]},
    )

    response = client.delete(f"{STAFF}/{member['id']}/user", headers=headers[Role.ADMIN])

    assert response.status_code == 200 and response.json()["user"] is None
    user = db_session.scalars(select(User).where(User.username == "karim")).one()
    assert user.is_active  # the account itself is untouched
    assert (
        client.delete(f"{STAFF}/{member['id']}/user", headers=headers[Role.ADMIN]).status_code
        == 404
    )


def test_leaving_deactivates_the_linked_user(
    client: TestClient, headers: H, db_session: Session
) -> None:
    member = add(client, headers[Role.ADMIN])
    password = client.post(
        f"{STAFF}/{member['id']}/user",
        headers=headers[Role.ADMIN],
        json={"username": "karim", "roles": ["teacher"]},
    ).json()["temporary_password"]
    url = f"{STAFF}/{member['id']}/status"

    on_leave = client.post(url, headers=headers[Role.REGISTRAR], json={"status": "on_leave"})
    assert on_leave.json()["status"] == "on_leave" and on_leave.json()["user"]["is_active"] is True

    left = client.post(
        url, headers=headers[Role.REGISTRAR], json={"status": "left", "reason": "Moved away"}
    )

    assert left.json()["status"] == "left"
    assert left.json()["user"]["is_active"] is False
    assert error_code(login(client, "karim", password)) == "invalid_credentials"
    summaries = [
        e.summary
        for e in db_session.scalars(select(AuditLog).where(AuditLog.entity_type == "staff"))
    ]
    assert any("to left: Moved away" in s for s in summaries)
    same = client.post(url, headers=headers[Role.REGISTRAR], json={"status": "left"})
    assert field_codes(same) == {("status", "unchanged")}


def test_user_accounts_need_users_manage(client: TestClient, headers: H) -> None:
    member = add(client, headers[Role.ADMIN])

    response = client.post(
        f"{STAFF}/{member['id']}/user",
        headers=headers[Role.REGISTRAR],
        json={"username": "k", "roles": ["teacher"]},
    )

    assert response.status_code == 403
    assert (
        client.delete(f"{STAFF}/{member['id']}/user", headers=headers[Role.REGISTRAR]).status_code
        == 403
    )


# --- photo ------------------------------------------------------------------------------------


def test_photo_upload_replace_and_delete(client: TestClient, headers: H, settings: Any) -> None:
    member = add(client, headers[Role.ADMIN])
    url = f"{STAFF}/{member['id']}/photo"

    first = client.post(
        url, headers=headers[Role.REGISTRAR], files={"file": ("p.png", png(), "image/png")}
    )
    second = client.post(
        url, headers=headers[Role.REGISTRAR], files={"file": ("p.png", png(), "image/png")}
    )

    assert first.status_code == second.status_code == 200
    assert first.json()["photo_url"] != second.json()["photo_url"]
    files = [p for p in settings.UPLOAD_DIR.rglob("*") if p.is_file()]
    assert len(files) == 1  # the replaced photo's file is gone
    photo = client.get(second.json()["photo_url"], headers=headers[Role.ACCOUNTANT])
    with Image.open(io.BytesIO(photo.content)) as image:
        assert (image.format, image.size) == ("JPEG", (600, 400))
    bad = client.post(
        url,
        headers=headers[Role.REGISTRAR],
        files={"file": ("p.png", b"not an image", "image/png")},
    )
    assert field_codes(bad) == {("file", "unsupported_file_type")}
    assert client.delete(url, headers=headers[Role.REGISTRAR]).status_code == 204
    assert client.get(url, headers=headers[Role.REGISTRAR]).status_code == 404


# --- rule 28 ----------------------------------------------------------------------------------


@pytest.mark.parametrize("role", [Role.TEACHER])
def test_reading_needs_staff_read(client: TestClient, headers: H, role: Role) -> None:
    member = add(client, headers[Role.ADMIN])

    assert client.get(STAFF, headers=headers[role]).status_code == 403
    assert client.get(f"{STAFF}/{member['id']}", headers=headers[role]).status_code == 403
    assert client.get(f"{STAFF}/{member['id']}/photo", headers=headers[role]).status_code == 403


@pytest.mark.parametrize("role", [Role.ACCOUNTANT, Role.TEACHER])
def test_writing_needs_staff_write(client: TestClient, headers: H, role: Role) -> None:
    member = add(client, headers[Role.ADMIN])
    url = f"{STAFF}/{member['id']}"

    assert client.post(STAFF, headers=headers[role], json=body()).status_code == 403
    assert client.patch(url, headers=headers[role], json={"phone": "1"}).status_code == 403
    assert (
        client.post(f"{url}/status", headers=headers[role], json={"status": "on_leave"}).status_code
        == 403
    )
    assert (
        client.post(
            f"{url}/photo", headers=headers[role], files={"file": ("p.png", png(), "image/png")}
        ).status_code
        == 403
    )


def test_signed_out_is_401(client: TestClient) -> None:
    assert client.get(STAFF).status_code == 401
    assert client.post(STAFF, json=body()).status_code == 401


@pytest.mark.parametrize(
    ("method", "suffix", "payload"),
    [
        ("get", "", None),
        ("patch", "", {"phone": "0700 111 222"}),
        ("post", "/status", {"status": "left"}),
        ("get", "/photo", None),
        ("post", "/user", {"username": "karim", "roles": ["teacher"]}),
        ("delete", "/user", None),
    ],
)
def test_unknown_staff_is_404(
    client: TestClient, headers: H, method: str, suffix: str, payload: Any
) -> None:
    response = client.request(
        method, f"{STAFF}/9999{suffix}", headers=headers[Role.ADMIN], json=payload
    )

    assert response.status_code == 404
    assert error_code(response) == "not_found"
