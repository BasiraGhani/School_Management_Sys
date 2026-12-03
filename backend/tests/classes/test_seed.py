"""seed_reference (P2-03); the CLI command is tested in tests/test_cli.py."""

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.permissions import Role
from app.modules.classes.models import GradeLevel, Shift
from app.modules.classes.service import seed_reference

H = dict[Role, dict[str, str]]


def grades(db: Session) -> list[tuple[int, str]]:
    return [
        (g.level_number, g.name)
        for g in db.scalars(select(GradeLevel).order_by(GradeLevel.level_number))
    ]


def shifts(db: Session) -> list[str]:
    return list(db.scalars(select(Shift.name).order_by(Shift.id)))


def test_seeding_twice_leaves_twelve_grades_and_two_shifts(db_session: Session) -> None:
    assert seed_reference(db_session) == (12, 2)
    assert seed_reference(db_session) == (0, 0)

    assert [n for n, _ in grades(db_session)] == list(range(1, 13))
    assert grades(db_session)[0] == (1, "صنف ۱")  # noqa: RUF001  (Dari, the default language)
    assert grades(db_session)[11] == (12, "صنف ۱۲")
    assert shifts(db_session) == ["صبح", "بعد از ظهر"]


def test_names_follow_the_school_language_and_a_rerun_adds_nothing(
    client: TestClient, headers: H, db_session: Session
) -> None:
    client.put("/api/v1/settings", headers=headers[Role.ADMIN], json={"default_language": "en"})
    seed_reference(db_session)
    assert grades(db_session)[6] == (7, "Grade 7")
    assert shifts(db_session) == ["Morning", "Afternoon"]

    client.put("/api/v1/settings", headers=headers[Role.ADMIN], json={"default_language": "ps"})
    assert seed_reference(db_session) == (0, 0)


def test_seeding_fills_gaps_and_keeps_what_the_school_entered(db_session: Session) -> None:
    db_session.add(GradeLevel(name="Seventh", level_number=7))
    db_session.add(Shift(name="Evening"))
    db_session.add(Shift(name="سهار"))  # the morning shift, entered in Pashto
    db_session.flush()

    assert seed_reference(db_session) == (11, 1)
    assert grades(db_session)[6] == (7, "Seventh")
    assert shifts(db_session) == ["Evening", "سهار", "بعد از ظهر"]


def test_seeded_rows_are_audited_without_an_actor(db_session: Session) -> None:
    from app.core.audit import AuditLog

    seed_reference(db_session)

    entries = db_session.scalars(
        select(AuditLog).where(AuditLog.entity_type.in_(["grade_level", "shift"]))
    ).all()
    assert len(entries) == 14
    assert {e.user_id for e in entries} == {None}
