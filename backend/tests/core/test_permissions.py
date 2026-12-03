"""Permission matrix (ARCHITECTURE.md §4.2) and the require()/require_any() dependencies."""

import re
from dataclasses import dataclass
from pathlib import Path

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.permissions import (
    ROLE_PERMISSIONS,
    Permission,
    Role,
    permissions_for,
    require,
    require_any,
)
from app.modules.users.models import UserRole
from tests.auth.helpers import bearer, error_code, login
from tests.factories import make_user

ARCHITECTURE = Path(__file__).resolve().parents[3] / "docs" / "ARCHITECTURE.md"
ROLE_COLUMNS = [Role.ADMIN, Role.REGISTRAR, Role.ACCOUNTANT, Role.TEACHER]


def documented_matrix() -> dict[str, dict[Role, bool]]:
    """The §4.2 table: permission → role → granted ("✓" or "✓ (own)")."""
    text = ARCHITECTURE.read_text(encoding="utf-8")
    section = text[text.index("### 4.2 Permissions") : text.index("### 4.3")]
    matrix: dict[str, dict[Role, bool]] = {}
    for line in section.splitlines():
        match = re.match(r"^\|\s*`([a-z_]+:[a-z_]+)`\s*\|(.*)\|\s*$", line)
        if match:
            cells = [cell.strip() for cell in match.group(2).split("|")]
            assert len(cells) == len(ROLE_COLUMNS), line
            matrix[match.group(1)] = {
                role: cell.startswith("✓") for role, cell in zip(ROLE_COLUMNS, cells, strict=True)
            }
    return matrix


MATRIX = documented_matrix()
CELLS = [(perm, role, granted) for perm, row in MATRIX.items() for role, granted in row.items()]


def test_the_documented_table_was_read() -> None:
    assert len(MATRIX) == 35
    assert MATRIX["users:manage"] == {
        Role.ADMIN: True,
        Role.REGISTRAR: False,
        Role.ACCOUNTANT: False,
        Role.TEACHER: False,
    }


def test_code_and_document_list_the_same_permissions() -> None:
    assert set(MATRIX) == {p.value for p in Permission}


@pytest.mark.parametrize(
    ("permission", "role", "granted"), CELLS, ids=[f"{p}-{r}" for p, r, _ in CELLS]
)
def test_every_cell_of_the_matrix(permission: str, role: Role, granted: bool) -> None:
    assert (Permission(permission) in ROLE_PERMISSIONS[role]) is granted


def test_admin_has_every_permission() -> None:
    assert ROLE_PERMISSIONS[Role.ADMIN] == frozenset(Permission)


@dataclass
class FakeUser:
    roles: set[Role]


def test_a_user_with_two_roles_has_the_union() -> None:
    both = permissions_for(FakeUser({Role.REGISTRAR, Role.ACCOUNTANT}))

    assert both == ROLE_PERMISSIONS[Role.REGISTRAR] | ROLE_PERMISSIONS[Role.ACCOUNTANT]
    assert Permission.STUDENTS_WRITE in both  # registrar only
    assert Permission.STAFF_READ_SALARY in both  # accountant only


def test_a_user_without_roles_has_no_permissions() -> None:
    assert permissions_for(FakeUser(set())) == frozenset()


def test_require_needs_at_least_one_permission() -> None:
    with pytest.raises(ValueError):
        require()
    with pytest.raises(ValueError):
        require_any()


# --- through the API --------------------------------------------------------------------------


@pytest.fixture
def app(app: FastAPI) -> FastAPI:
    @app.get("/api/v1/test/users", dependencies=[Depends(require(Permission.USERS_MANAGE))])
    def users_only() -> dict[str, bool]:
        return {"ok": True}

    @app.get(
        "/api/v1/test/all",
        dependencies=[Depends(require(Permission.STUDENTS_WRITE, Permission.STAFF_READ_SALARY))],
    )
    def needs_both() -> dict[str, bool]:
        return {"ok": True}

    @app.get(
        "/api/v1/test/any",
        dependencies=[
            Depends(require_any(Permission.PAYMENTS_COLLECT, Permission.ENROLLMENT_MANAGE))
        ],
    )
    def needs_either() -> dict[str, bool]:
        return {"ok": True}

    return app


def token(client: TestClient, username: str) -> dict[str, str]:
    return bearer(login(client, username).json()["access_token"])


def test_missing_permission_is_403_forbidden(client: TestClient, db_session: Session) -> None:
    make_user(db_session, username="reg", roles=[Role.REGISTRAR])

    response = client.get("/api/v1/test/users", headers=token(client, "reg"))

    assert response.status_code == 403
    assert error_code(response) == "forbidden"
    assert response.json()["error"]["details"] == {"required": ["users:manage"], "match": "all"}


def test_holding_the_permission_passes(client: TestClient, db_session: Session) -> None:
    make_user(db_session, username="boss", roles=[Role.ADMIN])

    assert client.get("/api/v1/test/users", headers=token(client, "boss")).json() == {"ok": True}


def test_no_token_is_401(client: TestClient) -> None:
    response = client.get("/api/v1/test/users")

    assert response.status_code == 401
    assert error_code(response) == "not_authenticated"


def test_require_needs_all_and_two_roles_combine(client: TestClient, db_session: Session) -> None:
    make_user(db_session, username="reg", roles=[Role.REGISTRAR])
    make_user(db_session, username="acc", roles=[Role.ACCOUNTANT])
    make_user(db_session, username="both", roles=[Role.REGISTRAR, Role.ACCOUNTANT])

    assert client.get("/api/v1/test/all", headers=token(client, "reg")).status_code == 403
    assert client.get("/api/v1/test/all", headers=token(client, "acc")).status_code == 403
    assert client.get("/api/v1/test/all", headers=token(client, "both")).status_code == 200


def test_require_any_needs_one(client: TestClient, db_session: Session) -> None:
    make_user(db_session, username="reg", roles=[Role.REGISTRAR])
    make_user(db_session, username="acc", roles=[Role.ACCOUNTANT])
    make_user(db_session, username="tea", roles=[Role.TEACHER])

    assert client.get("/api/v1/test/any", headers=token(client, "reg")).status_code == 200
    assert client.get("/api/v1/test/any", headers=token(client, "acc")).status_code == 200
    teacher = client.get("/api/v1/test/any", headers=token(client, "tea"))
    assert teacher.status_code == 403
    assert teacher.json()["error"]["details"]["match"] == "any"


def test_password_change_gate_comes_before_permissions(
    client: TestClient, db_session: Session
) -> None:
    make_user(db_session, username="newboss", roles=[Role.ADMIN], must_change_password=True)

    response = client.get("/api/v1/test/users", headers=token(client, "newboss"))

    assert response.status_code == 403
    assert error_code(response) == "password_change_required"


def test_permissions_follow_role_changes_immediately(
    client: TestClient, db_session: Session
) -> None:
    user = make_user(db_session, username="promoted", roles=[Role.REGISTRAR])
    headers = token(client, "promoted")
    assert client.get("/api/v1/test/users", headers=headers).status_code == 403

    user.role_links.append(UserRole(role=Role.ADMIN))
    db_session.flush()

    # Same access token: permissions come from the database, not from the token's claims.
    assert client.get("/api/v1/test/users", headers=headers).status_code == 200


def test_me_lists_the_union_of_permissions(client: TestClient, db_session: Session) -> None:
    make_user(db_session, username="both", roles=[Role.TEACHER, Role.ACCOUNTANT])

    body = client.get("/api/v1/auth/me", headers=token(client, "both")).json()

    expected = ROLE_PERMISSIONS[Role.TEACHER] | ROLE_PERMISSIONS[Role.ACCOUNTANT]
    assert body["permissions"] == sorted(p.value for p in expected)
