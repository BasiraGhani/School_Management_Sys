"""A small school made through the API, for tests that need real, committed data (copying a
database, backups): a year, a grade, a class, two enrolled students with an invoice each, a
payment, and an expense."""

from typing import Any

from fastapi.testclient import TestClient

from app.core import clock
from tests.academics.helpers import Y1405, create_year
from tests.students.helpers import admit


def populate_school(client: TestClient, h: dict[str, str]) -> list[dict[str, Any]]:
    """Fill the database behind `client` (signed in as an admin with headers `h`); returns
    the two students."""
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
    category = client.post("/api/v1/expense-categories", headers=h, json={"name": "Rent"}).json()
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
    return students
