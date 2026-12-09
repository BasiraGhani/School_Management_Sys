"""Demo data (P9-06): `seed-demo` and the reconciliation checks.

A small school (one class per grade, 24 students) keeps the tests quick; the full size is
measured in docs/PERFORMANCE.md."""

import datetime as dt
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app import cli, demo, reconcile
from app.core.config import get_settings
from app.core.db import create_db_engine
from app.modules.academics.models import AcademicYear
from app.modules.classes.models import Section
from app.modules.invoices.models import Invoice
from app.modules.marks.models import Mark
from app.modules.payments.models import Payment
from app.modules.promotion import service as promotion
from app.modules.results import service as results_service
from app.modules.results.models import AnnualResult
from app.modules.students.models import Student
from app.modules.timetable.models import TimetableEntry
from tests.conftest import make_alembic_config, sqlite_url

SMALL = demo.DemoSize(
    sections_per_grade=1, students=24, staff=16, teachers=14, attendance_days=10, invoice_months=2
)
TODAY = dt.date(2026, 12, 8)  # 17 Qaws 1405


def seed(db: Session, **kwargs: object) -> demo.DemoReport:
    return demo.seed_demo(db, reference=TODAY, size=SMALL, **kwargs)  # type: ignore[arg-type]


def test_a_small_demo_school_is_seeded_and_reconciles(db_session: Session) -> None:
    report = seed(db_session)

    counts = report.counts
    assert counts["students"] == 24
    assert counts["sections"] == 12
    assert counts["staff"] == 16
    assert counts["invoices"] == 48  # two months
    assert counts["payments"] > 0
    assert counts["marks"] > 0
    assert counts["payroll_items"] == 16
    assert counts["timetable_entries"] > 0
    assert {"admin", "office", "cashier", "teacher01"} <= {u for u, _ in report.logins}
    results = reconcile.run_checks(db_session)
    assert [(r.name, r.problems) for r in results if not r.ok] == []
    assert all(r.checked > 0 for r in results if r.name != "results")


def test_no_teacher_is_in_two_classes_at_once(db_session: Session) -> None:
    seed(db_session)

    clashes = db_session.execute(
        select(TimetableEntry.staff_id, TimetableEntry.day_of_week, TimetableEntry.period_id)
        .group_by(TimetableEntry.staff_id, TimetableEntry.day_of_week, TimetableEntry.period_id)
        .having(func.count() > 1)
    ).all()

    assert clashes == []


def test_the_demo_refuses_a_school_that_exists(db_session: Session) -> None:
    seed(db_session)

    with pytest.raises(demo.DemoError, match="already has a school"):
        seed(db_session)

    demo.erase(db_session)
    seed(db_session)
    assert db_session.scalar(select(func.count()).select_from(Student)) == 24


@pytest.fixture
def two_databases(tmp_path: Path) -> Iterator[tuple[Engine, Engine]]:
    engines = []
    for name in ("a", "b"):
        url = sqlite_url(tmp_path / f"{name}.db")
        command.upgrade(make_alembic_config(url), "head")
        engines.append(create_db_engine(url))
    yield engines[0], engines[1]
    for engine in engines:
        engine.dispose()


def snapshot(
    engine: Engine, seed_value: int, *, with_results: bool = False
) -> tuple[list[object], ...]:
    with Session(engine) as db, db.begin():
        demo.seed_demo(db, seed=seed_value, reference=TODAY, size=SMALL, with_results=with_results)
    with Session(engine) as db:
        return (
            list(db.scalars(select(Student.first_name).order_by(Student.id))),
            list(db.scalars(select(Mark.marks_obtained).order_by(Mark.id))),
            list(db.scalars(select(Payment.amount).order_by(Payment.id))),
            list(db.scalars(select(Invoice.invoice_no).order_by(Invoice.id))),
        )


def test_the_same_seed_and_date_give_the_same_school(two_databases: tuple[Engine, Engine]) -> None:
    first, second = two_databases

    assert snapshot(first, 7) == snapshot(second, 7)


def test_with_results_the_rest_of_the_demo_is_unchanged(
    two_databases: tuple[Engine, Engine],
) -> None:
    first, second = two_databases

    plain = snapshot(first, 7)
    full = snapshot(second, 7, with_results=True)

    assert plain[0] == full[0]  # students
    assert plain[2:] == full[2:]  # payments, invoices
    assert full[1][: len(plain[1])] == plain[1]  # the midterm marks come first, unchanged


def test_with_results_every_class_has_final_results_and_promotion_works(
    db_session: Session,
) -> None:
    seed(db_session, with_results=True)

    sections = db_session.scalars(select(Section)).all()
    years = db_session.scalars(select(AcademicYear).order_by(AcademicYear.start_date)).all()
    assert all(results_service.is_finalized(db_session, s.id) for s in sections)
    assert db_session.scalar(select(func.count()).select_from(AnnualResult)) == 24
    assert [(y.name, y.is_current) for y in years] == [("1405", True), ("1406", False)]
    checks = {r.name: r for r in reconcile.run_checks(db_session)}
    assert checks["results"].checked == 24 and checks["results"].ok
    preview = promotion.preview(db_session, source=years[0], target_year_id=years[1].id)
    actions = {student.action.value for sec in preview.sections for student in sec.students}
    assert "promote" in actions
    assert "graduate" in actions  # grade 12


def test_reconcile_finds_totals_that_do_not_add_up(db_session: Session) -> None:
    seed(db_session)
    invoice = db_session.scalars(select(Invoice).where(Invoice.paid_total > 0)).first()
    assert invoice is not None
    invoice.paid_total -= 1
    mark = db_session.scalars(select(Mark).where(Mark.marks_obtained.is_not(None))).first()
    assert mark is not None
    mark.marks_obtained = 1000
    db_session.flush()

    failed = {r.name: r.problems for r in reconcile.run_checks(db_session) if not r.ok}

    assert any(invoice.invoice_no in p for p in failed["invoices"])
    assert any("1000 of" in p for p in failed["marks"])
    assert "student ledgers" in failed


@pytest.fixture
def cli_school(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    url = sqlite_url(tmp_path / "cli.db")
    command.upgrade(make_alembic_config(url), "head")
    monkeypatch.setenv("DATABASE_URL", url)
    get_settings.cache_clear()
    monkeypatch.setattr(demo, "DemoSize", lambda: SMALL)
    yield url
    get_settings.cache_clear()


def test_the_commands(cli_school: str, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["seed-demo", "--date", TODAY.isoformat()]) == 0
    out = capsys.readouterr().out
    assert "Reconciliation:" in out and "finance reports: 2 checked, ok" in out
    assert f"password {demo.DEMO_PASSWORD}" in out

    assert cli.main(["seed-demo", "--date", TODAY.isoformat()]) == 1  # not empty
    assert cli.main(["seed-demo", "--force"]) == 1  # no terminal and no --yes
    assert "already has a school" in capsys.readouterr().err
    assert cli.main(["seed-demo", "--date", TODAY.isoformat(), "--force", "--yes"]) == 0

    assert cli.main(["reconcile"]) == 0
    assert "Every check passed." in capsys.readouterr().out
