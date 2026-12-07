"""Copying a SQLite school into PostgreSQL (P9-01, scripts/sqlite_to_postgres.py).

The source is a temporary SQLite file filled through the API; the target is a separate schema
of the PostgreSQL test database, built with the migrations."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core import clock
from app.core.db import create_db_engine
from app.core.permissions import Role
from app.dbcopy import CopyError, copy_urls
from app.main import create_app
from app.modules.fees.models import FeeType
from tests.academics.helpers import Y1405, create_year
from tests.auth.helpers import bearer, login
from tests.conftest import make_alembic_config, make_settings, sqlite_url
from tests.factories import make_user
from tests.students.helpers import admit

SCHEMA = "copy_test"


def alembic_upgrade(url: str) -> None:
    # configparser treats % specially; escape the URL's percent-encoding.
    command.upgrade(make_alembic_config(url.replace("%", "%%")), "head")


@pytest.fixture
def target(database_url: str) -> Iterator[str]:
    """An empty schema in the PostgreSQL test database, reached through `search_path`."""
    admin = create_db_engine(database_url)
    with admin.begin() as connection:
        connection.exec_driver_sql(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE")
        connection.exec_driver_sql(f"CREATE SCHEMA {SCHEMA}")
    url = (
        make_url(database_url)
        .update_query_dict({"options": f"-csearch_path={SCHEMA}"})
        .render_as_string(hide_password=False)
    )
    yield url
    with admin.begin() as connection:
        connection.exec_driver_sql(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE")
    admin.dispose()


@pytest.fixture
def source(tmp_path: Path) -> str:
    """A small school in SQLite: a year, a class, two students with invoices, a payment and an
    expense, all made through the API."""
    url = sqlite_url(tmp_path / "school.db")
    alembic_upgrade(url)
    engine = create_db_engine(url)
    with Session(engine) as db, db.begin():
        make_user(db, username="boss", roles=[Role.ADMIN])
    engine.dispose()
    app = create_app(make_settings(DATABASE_URL=url, UPLOAD_DIR=tmp_path / "uploads"))
    with TestClient(app) as client:
        h = bearer(login(client, "boss").json()["access_token"])
        year = create_year(client, h, Y1405)
        grade = client.post(
            "/api/v1/grade-levels", headers=h, json={"name": "Grade 7", "level_number": 7}
        ).json()
        section = client.post(
            "/api/v1/sections",
            headers=h,
            json={
                "academic_year_id": year["id"],
                "grade_level_id": grade["id"],
                "name": "A",
                "gender": "mixed",
            },
        ).json()
        tuition = client.post(
            "/api/v1/fee-types",
            headers=h,
            json={"name": "Tuition", "code": "TUITION", "frequency": "monthly"},
        ).json()
        client.put(
            "/api/v1/fee-plans",
            headers=h,
            json={
                "academic_year_id": year["id"],
                "cells": [
                    {"grade_level_id": grade["id"], "fee_type_id": tuition["id"], "amount": 1500}
                ],
            },
        )
        students: list[dict[str, Any]] = []
        for name in ("Ali", "Zahra"):
            s = admit(client, h, first_name=name)
            client.post(
                "/api/v1/enrollments",
                headers=h,
                json={
                    "student_id": s["id"],
                    "section_id": section["id"],
                    "enrolled_on": "2026-04-01",
                },
            )
            students.append(s)
        client.post(
            "/api/v1/invoices/generate",
            headers=h,
            json={"period_year": 1405, "period_month": 7, "due_date": "2026-10-10"},
        )
        paid = client.post(
            "/api/v1/payments",
            headers=h,
            json={
                "student_id": students[0]["id"],
                "amount": 900,
                "paid_on": clock.today().isoformat(),
                "method": "cash",
            },
        )
        assert paid.status_code == 201, paid.text
        category = client.post(
            "/api/v1/expense-categories", headers=h, json={"name": "Rent"}
        ).json()
        client.post(
            "/api/v1/expenses",
            headers=h,
            json={
                "expense_date": clock.today().isoformat(),
                "category_id": category["id"],
                "amount": 5000,
                "description": "Rent",
            },
        )
    return url


def test_a_school_is_copied_with_matching_counts_and_totals(source: str, target: str) -> None:
    alembic_upgrade(target)

    report = copy_urls(source, target)

    assert report.mismatches == []
    assert report.counts["students"] == (2, 2)
    assert report.counts["invoices"] == (2, 2)
    assert report.totals["invoice totals"] == (3000, 3000)
    assert report.totals["payments"] == (900, 900)
    assert report.totals["expenses"] == (5000, 5000)
    assert report.counts["audit_logs"][0] > 0


def test_a_new_row_after_the_copy_gets_a_new_id(source: str, target: str) -> None:
    alembic_upgrade(target)
    copy_urls(source, target)

    engine: Engine = create_db_engine(target)
    with Session(engine) as db, db.begin():
        largest = db.scalar(select(func.max(FeeType.id)))
        added = FeeType(name="Books", code="BOOKS", frequency="annual", is_active=True)
        db.add(added)
        db.flush()
        assert added.id == (largest or 0) + 1
    engine.dispose()


def test_the_target_must_be_migrated_and_empty(source: str, target: str) -> None:
    with pytest.raises(CopyError, match="no schema"):
        copy_urls(source, target)
    alembic_upgrade(target)
    copy_urls(source, target)

    with pytest.raises(CopyError, match="not empty"):
        copy_urls(source, target)


def test_the_target_must_be_postgresql(source: str, tmp_path: Path) -> None:
    with pytest.raises(CopyError, match="must be PostgreSQL"):
        copy_urls(source, sqlite_url(tmp_path / "other.db"))
