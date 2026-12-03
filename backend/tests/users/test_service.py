import logging

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.errors import Conflict, ValidationFailed
from app.core.permissions import Role
from app.core.security import verify_password
from app.modules.users.service import create_user, get_user_by_username

PASSWORD = "plain-text-secret-123"


def test_create_user_hashes_the_password_and_normalises_the_username(db_session: Session) -> None:
    user = create_user(
        db_session,
        username=" Zahra.Ahmadi ",
        full_name="  Zahra Ahmadi ",
        password=PASSWORD,
        roles=[Role.REGISTRAR, Role.TEACHER],
    )

    assert user.username == "zahra.ahmadi"
    assert user.full_name == "Zahra Ahmadi"
    assert user.roles == {Role.REGISTRAR, Role.TEACHER}
    assert user.is_active is True
    assert user.must_change_password is True
    assert user.password_hash != PASSWORD
    assert verify_password(PASSWORD, user.password_hash)


def test_plaintext_password_is_stored_nowhere(db_session: Session) -> None:
    create_user(
        db_session, username="karim", full_name="Karim", password=PASSWORD, roles=[Role.ADMIN]
    )

    row = db_session.execute(text("SELECT * FROM users WHERE username = 'karim'")).one()
    assert all(PASSWORD not in str(value) for value in row)


def test_plaintext_password_is_not_logged(
    db_session: Session, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    create_user(
        db_session, username="nadia", full_name="Nadia", password=PASSWORD, roles=[Role.ADMIN]
    )
    with pytest.raises(Conflict), db_session.begin_nested():
        create_user(
            db_session, username="NADIA", full_name="Nadia", password=PASSWORD, roles=[Role.ADMIN]
        )

    assert PASSWORD not in caplog.text


def test_duplicate_username_in_any_case_is_a_conflict(db_session: Session) -> None:
    create_user(
        db_session, username="farid", full_name="Farid", password=PASSWORD, roles=[Role.ADMIN]
    )

    with pytest.raises(Conflict) as excinfo:
        create_user(
            db_session, username="FARID", full_name="Other", password=PASSWORD, roles=[Role.ADMIN]
        )

    assert excinfo.value.code == "duplicate"
    assert excinfo.value.details == {"field": "username"}


@pytest.mark.parametrize(
    ("username", "full_name", "password", "roles", "expected"),
    [
        ("ok", "Name", "short", [Role.ADMIN], [("password", "password_too_short")]),
        (
            "samepass1",
            "Name",
            "SamePass1",
            [Role.ADMIN],
            [("password", "password_same_as_username")],
        ),
        ("  ", "Name", PASSWORD, [Role.ADMIN], [("username", "required")]),
        ("ok", "   ", PASSWORD, [Role.ADMIN], [("full_name", "required")]),
        ("ok", "Name", PASSWORD, [], [("roles", "required")]),
    ],
)
def test_invalid_input_is_rejected_with_field_codes(
    db_session: Session,
    username: str,
    full_name: str,
    password: str,
    roles: list[Role],
    expected: list[tuple[str, str]],
) -> None:
    with pytest.raises(ValidationFailed) as excinfo:
        create_user(
            db_session, username=username, full_name=full_name, password=password, roles=roles
        )

    fields = [(f["field"], f["code"]) for f in excinfo.value.details["fields"]]
    assert fields == expected
    assert get_user_by_username(db_session, username) is None


def test_get_user_by_username_ignores_case(db_session: Session) -> None:
    user = create_user(
        db_session, username="hamid", full_name="Hamid", password=PASSWORD, roles=[Role.ADMIN]
    )

    assert get_user_by_username(db_session, " HAMID ") is user
    assert get_user_by_username(db_session, "nobody") is None
