import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError, StatementError
from sqlalchemy.orm import Session

from app.core.languages import Language
from app.core.permissions import Role
from app.modules.users.models import User, UserRole
from tests.factories import make_user


def test_username_is_stored_lower_case_and_trimmed(db_session: Session) -> None:
    user = make_user(db_session, username="  Ahmad.Karimi ")

    stored = db_session.execute(text("SELECT username FROM users WHERE id = :id"), {"id": user.id})
    assert stored.scalar_one() == "ahmad.karimi"


def test_username_is_unique_regardless_of_case(db_session: Session) -> None:
    make_user(db_session, username="Admin")

    with pytest.raises(IntegrityError), db_session.begin_nested():
        make_user(db_session, username="ADMIN")


def test_defaults_for_a_new_user(db_session: Session) -> None:
    user = User(username="new", full_name="New User", password_hash="x")
    db_session.add(user)
    db_session.flush()
    db_session.refresh(user)

    assert user.is_active is True
    assert user.must_change_password is True
    assert user.failed_login_count == 0
    assert user.locked_until is None
    assert user.preferred_language is None
    assert user.created_at.tzinfo is not None


def test_database_defaults_apply_without_the_orm(db_session: Session) -> None:
    db_session.execute(
        text(
            "INSERT INTO users (username, full_name, password_hash, created_at, updated_at) "
            "VALUES ('raw', 'Raw', 'x', '2026-01-01 00:00:00', '2026-01-01 00:00:00')"
        )
    )
    row = db_session.execute(
        text(
            "SELECT is_active, must_change_password, failed_login_count "
            "FROM users WHERE username = 'raw'"
        )
    ).one()

    assert (bool(row[0]), bool(row[1]), row[2]) == (True, True, 0)


def test_a_user_can_hold_several_roles_once_each(db_session: Session) -> None:
    user = make_user(db_session, roles=[Role.TEACHER, Role.REGISTRAR])

    assert user.roles == {Role.TEACHER, Role.REGISTRAR}
    with pytest.raises(IntegrityError), db_session.begin_nested():
        db_session.add(UserRole(user_id=user.id, role=Role.TEACHER))
        db_session.flush()


def test_roles_are_stored_as_strings(db_session: Session) -> None:
    user = make_user(db_session, roles=[Role.ACCOUNTANT])

    raw = db_session.execute(
        text("SELECT role FROM user_roles WHERE user_id = :id"), {"id": user.id}
    )
    assert raw.scalar_one() == "accountant"


def test_deleting_a_user_deletes_its_roles(db_session: Session) -> None:
    user = make_user(db_session, roles=[Role.ADMIN, Role.TEACHER])
    user_id = user.id

    db_session.delete(user)
    db_session.flush()

    remaining = db_session.scalars(select(UserRole).where(UserRole.user_id == user_id)).all()
    assert remaining == []


def test_preferred_language_accepts_only_known_languages(db_session: Session) -> None:
    user = make_user(db_session)
    user.preferred_language = Language.PS
    db_session.flush()
    assert user.preferred_language is Language.PS

    with pytest.raises(StatementError), db_session.begin_nested():
        user.preferred_language = "de"  # type: ignore[assignment]
        db_session.flush()


def test_repr_never_shows_the_password_hash(db_session: Session) -> None:
    user = make_user(db_session, username="ahmad")

    assert "argon2" not in repr(user)
    assert "ahmad" in repr(user)
