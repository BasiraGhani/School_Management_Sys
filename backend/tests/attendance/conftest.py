"""Shared set-up for the attendance tests: a school with a teacher and three students."""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.permissions import Role
from app.modules.users.models import User
from tests.academics.helpers import Y1405, create_year
from tests.auth.helpers import bearer, login
from tests.factories import _DEFAULT_HASH, DEFAULT_PASSWORD
from tests.students.helpers import admit

H = dict[Role, dict[str, str]]
TODAY = "2026-10-14"  # a Wednesday in 1405; Friday (6) is the default day off
NOW = datetime(2026, 10, 14, 6, 0, tzinfo=UTC)


class School:
    """1405 (current): Grade 7 A and B; Karim (user `karim`) teaches MATH in A. In A: Ali (roll
    1), Zahra (roll 2), both since 1 September, and Omid since 12 October; in B: Bahar."""

    def __init__(self, client: TestClient, headers: H) -> None:
        admin = self.admin = headers[Role.ADMIN]
        self.registrar = headers[Role.REGISTRAR]
        self.client = client
        self.year = create_year(client, admin, Y1405)
        self.grade = client.post(
            "/api/v1/grade-levels", headers=admin, json={"name": "Grade 7", "level_number": 7}
        ).json()
        self.a, self.b = self.section("A", self.year), self.section("B", self.year)
        math = client.post(
            "/api/v1/subjects", headers=admin, json={"name": "Mathematics", "code": "MATH"}
        ).json()
        client.put(
            f"/api/v1/grade-levels/{self.grade['id']}/subjects",
            headers=admin,
            json=[{"subject_id": math["id"], "sort_order": 1}],
        )
        self.karim = client.post(
            "/api/v1/staff",
            headers=admin,
            json={"first_name": "Karim", "gender": "male", "staff_type": "teacher"},
        ).json()
        client.post(
            f"/api/v1/staff/{self.karim['id']}/user",
            headers=admin,
            json={"username": "karim", "roles": ["teacher"]},
        )
        client.put(
            f"/api/v1/sections/{self.a['id']}/assignments",
            headers=admin,
            json=[{"subject_id": math["id"], "staff_id": self.karim["id"]}],
        )
        self.ali = self.enroll("Ali", self.a, "2026-09-01")
        self.zahra = self.enroll("Zahra", self.a, "2026-09-01", gender="female")
        self.omid = self.enroll("Omid", self.a, "2026-10-12")
        self.bahar = self.enroll("Bahar", self.b, "2026-09-01", gender="female")

    def section(self, name: str, year: dict[str, Any]) -> dict[str, Any]:
        body = {
            "academic_year_id": year["id"],
            "grade_level_id": self.grade["id"],
            "name": name,
            "gender": "mixed",
        }
        result: dict[str, Any] = self.client.post(
            "/api/v1/sections", headers=self.admin, json=body
        ).json()
        return result

    def enroll(self, name: str, section: dict[str, Any], on: str, **student: Any) -> dict[str, Any]:
        s = admit(self.client, self.registrar, first_name=name, **student)
        response = self.client.post(
            "/api/v1/enrollments",
            headers=self.registrar,
            json={"student_id": s["id"], "section_id": section["id"], "enrolled_on": on},
        )
        assert response.status_code == 201, response.text
        result: dict[str, Any] = response.json()
        return result

    def url(self, section: dict[str, Any]) -> str:
        return f"/api/v1/sections/{section['id']}/attendance"

    def day(self, *statuses: tuple[dict[str, Any], str], date: str = TODAY) -> dict[str, Any]:
        return {
            "date": date,
            "records": [{"enrollment_id": e["id"], "status": s} for e, s in statuses],
        }

    def everyone_in_a(self, date: str = TODAY, status: str = "present") -> dict[str, Any]:
        return self.day((self.ali, status), (self.zahra, status), (self.omid, status), date=date)


@pytest.fixture
def school(client: TestClient, headers: H, frozen_clock: Callable[[datetime], None]) -> School:
    frozen_clock(NOW)
    return School(client, headers)


@pytest.fixture
def karim(client: TestClient, db_session: Session, school: School) -> dict[str, str]:
    """Signed in as Karim, the teacher of 7A (given the test password)."""
    user = db_session.scalars(select(User).where(User.username == "karim")).one()
    user.password_hash, user.must_change_password = _DEFAULT_HASH, False
    db_session.flush()
    return bearer(login(client, "karim", DEFAULT_PASSWORD).json()["access_token"])
