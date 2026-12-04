"""Daily student attendance (P5-01)."""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.audit import AuditLog
from app.core.permissions import Role
from app.modules.attendance.models import StudentAttendance
from app.modules.users.models import User
from tests.academics.helpers import Y1404, Y1405, YEARS, create_year, field_codes
from tests.auth.helpers import bearer, error_code, login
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


def stored(db: Session, date: str = TODAY) -> int:
    count: int = db.scalar(
        select(func.count())
        .select_from(StudentAttendance)
        .where(StudentAttendance.date == datetime.fromisoformat(date).date())
    )
    return count


# --- reading and saving -----------------------------------------------------------------------


def test_a_day_not_taken_lists_the_roll(client: TestClient, school: School) -> None:
    response = client.get(school.url(school.a), headers=school.registrar, params={"date": TODAY})

    assert response.status_code == 200
    day = response.json()
    assert (day["taken"], day["taken_by"], day["is_day_off"]) == (False, None, False)
    assert [(s["first_name"], s["roll_no"], s["status"]) for s in day["students"]] == [
        ("Ali", 1, None),
        ("Zahra", 2, None),
        ("Omid", 3, None),
    ]


def test_save_a_day_and_read_it_back(
    client: TestClient, school: School, db_session: Session
) -> None:
    body = school.day((school.ali, "present"), (school.zahra, "absent"), (school.omid, "late"))
    body["records"][1]["note"] = "Sick note expected"

    response = client.put(school.url(school.a), headers=school.registrar, json=body)

    assert response.status_code == 200, response.text
    day = response.json()
    assert day["taken"] is True
    registrar = db_session.scalars(select(User).where(User.username == "as-registrar")).one()
    assert day["taken_by"] == registrar.full_name
    assert [(s["first_name"], s["status"], s["note"]) for s in day["students"]] == [
        ("Ali", "present", None),
        ("Zahra", "absent", "Sick note expected"),
        ("Omid", "late", None),
    ]
    again = client.get(school.url(school.a), headers=school.admin, params={"date": TODAY}).json()
    assert again["students"] == day["students"]
    entry = db_session.scalars(
        select(AuditLog).where(AuditLog.entity_type == "attendance_session")
    ).one()
    assert entry.action == "create"
    assert entry.summary == (
        "Took attendance for Grade 7 A on 2026-10-14: 1 present, 1 absent, 1 late"
    )


def test_saving_twice_updates_and_says_how_many_changed(
    client: TestClient, school: School, db_session: Session
) -> None:
    client.put(school.url(school.a), headers=school.registrar, json=school.everyone_in_a())
    body = school.day((school.ali, "present"), (school.zahra, "sick"), (school.omid, "absent"))

    response = client.put(school.url(school.a), headers=school.registrar, json=body)

    assert response.status_code == 200
    assert [s["status"] for s in response.json()["students"]] == ["present", "sick", "absent"]
    assert stored(db_session) == 3
    entries = db_session.scalars(
        select(AuditLog).where(AuditLog.entity_type == "attendance_session").order_by(AuditLog.id)
    ).all()
    assert [e.action for e in entries] == ["create", "update"]
    assert (
        entries[1].summary == "Updated attendance for Grade 7 A on 2026-10-14: 2 status(es) changed"
    )
    assert entries[1].changes is not None
    assert entries[1].changes["statuses_changed"] == [None, 2]


# --- who must be on the list ------------------------------------------------------------------


def test_everyone_on_the_roll_is_needed(
    client: TestClient, school: School, db_session: Session
) -> None:
    response = client.put(
        school.url(school.a),
        headers=school.registrar,
        json=school.day((school.ali, "present")),
    )

    assert response.status_code == 422
    assert ("records", "missing") in field_codes(response)
    missing = response.json()["error"]["details"]["missing"]
    assert [(m["enrollment_id"], m["name"]) for m in missing] == [
        (school.zahra["id"], "Zahra"),
        (school.omid["id"], "Omid"),
    ]
    assert stored(db_session) == 0


def test_records_for_other_students_or_twice_are_refused(
    client: TestClient, school: School, db_session: Session
) -> None:
    body = school.everyone_in_a()
    body["records"] += [
        {"enrollment_id": school.bahar["id"], "status": "present"},
        {"enrollment_id": school.ali["id"], "status": "absent"},
    ]

    response = client.put(school.url(school.a), headers=school.registrar, json=body)

    assert field_codes(response) == {
        ("records.3.enrollment_id", "not_enrolled"),
        ("records.4.enrollment_id", "duplicate"),
    }
    assert stored(db_session) == 0


def test_the_roll_follows_enrollment_dates(client: TestClient, school: School) -> None:
    """Omid joined on 12 October; Zahra left on 13 October."""
    client.post(
        f"/api/v1/enrollments/{school.zahra['id']}/withdraw",
        headers=school.registrar,
        json={"date": "2026-10-13", "reason": "Moved"},
    )

    def names(date: str) -> list[str]:
        day = client.get(school.url(school.a), headers=school.admin, params={"date": date})
        return [s["first_name"] for s in day.json()["students"]]

    assert names("2026-10-11") == ["Ali", "Zahra"]
    assert names("2026-10-12") == ["Ali", "Zahra", "Omid"]
    assert names("2026-10-13") == ["Ali", "Omid"]
    early = school.day((school.ali, "present"), (school.omid, "present"), date="2026-10-11")
    response = client.put(school.url(school.a), headers=school.registrar, json=early)
    assert ("records.1.enrollment_id", "not_enrolled") in field_codes(response)
    assert ("records", "missing") in field_codes(response)  # Zahra was still there


def test_a_transferred_student_moves_with_their_day(
    client: TestClient, school: School, db_session: Session
) -> None:
    client.put(school.url(school.a), headers=school.registrar, json=school.everyone_in_a())
    client.post(
        f"/api/v1/enrollments/{school.ali['id']}/transfer",
        headers=school.registrar,
        json={"section_id": school.b["id"]},
    )

    in_b = school.day((school.bahar, "present"), (school.ali, "late"))
    response = client.put(school.url(school.b), headers=school.registrar, json=in_b)

    assert response.status_code == 200, response.text
    assert [s["first_name"] for s in response.json()["students"]] == ["Bahar", "Ali"]
    assert stored(db_session) == 4  # Ali's day moved to B, not copied


# --- dates ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("date", "code"),
    [
        ("2026-10-15", "in_future"),
        ("2026-03-20", "outside_year"),  # the last day of 1404
    ],
)
def test_future_dates_and_dates_outside_the_year_are_refused(
    client: TestClient, school: School, date: str, code: str
) -> None:
    response = client.put(
        school.url(school.a), headers=school.registrar, json=school.everyone_in_a(date)
    )

    assert response.status_code == 422
    assert ("date", code) in field_codes(response)


def test_a_day_off_needs_manage_and_force(
    client: TestClient,
    headers: H,
    school: School,
    karim: dict[str, str],
    frozen_clock: Callable[[datetime], None],
) -> None:
    frozen_clock(datetime(2026, 10, 17, 6, 0, tzinfo=UTC))  # Saturday; Friday was yesterday
    # Sign in again at the new time (the earlier tokens have expired).
    karim = bearer(login(client, "karim", DEFAULT_PASSWORD).json()["access_token"])
    school.registrar = bearer(login(client, "as-registrar").json()["access_token"])
    friday = school.everyone_in_a("2026-10-16")

    assert ("date", "day_off") in field_codes(
        client.put(school.url(school.a), headers=school.registrar, json=friday)
    )
    teacher = client.put(school.url(school.a), headers=karim, json={**friday, "force": True})
    assert ("date", "day_off") in field_codes(teacher)
    forced = client.put(
        school.url(school.a), headers=school.registrar, json={**friday, "force": True}
    )
    assert forced.status_code == 200
    assert forced.json()["is_day_off"] is True


def test_nothing_is_saved_in_a_closed_year(client: TestClient, headers: H, school: School) -> None:
    old = create_year(client, school.admin, Y1404)
    section = school.section("A", old)
    client.post(f"{YEARS}/{old['id']}/close", headers=school.admin)

    response = client.put(
        f"/api/v1/sections/{section['id']}/attendance",
        headers=school.registrar,
        json={"date": "2026-01-10", "records": []},
    )

    assert response.status_code == 409
    assert error_code(response) == "year_closed"


# --- teachers ---------------------------------------------------------------------------------


@pytest.mark.parametrize("date", ["2026-10-14", "2026-10-13", "2026-10-12"])
def test_a_teacher_saves_today_and_within_the_window(
    client: TestClient, school: School, karim: dict[str, str], date: str
) -> None:
    response = client.put(school.url(school.a), headers=karim, json=school.everyone_in_a(date))

    assert response.status_code == 200, response.text
    assert response.json()["taken_by"] == "Karim"


def test_a_teacher_cannot_go_back_further(
    client: TestClient, school: School, karim: dict[str, str]
) -> None:
    body = school.day((school.ali, "present"), (school.zahra, "present"), date="2026-10-11")

    response = client.put(school.url(school.a), headers=karim, json=body)

    assert response.status_code == 403
    assert error_code(response) == "edit_window_closed"
    assert response.json()["error"]["details"] == {"window_days": 2, "earliest": "2026-10-12"}
    # The office can still correct it.
    assert client.put(school.url(school.a), headers=school.registrar, json=body).status_code == 200


def test_a_teacher_stays_in_their_sections(
    client: TestClient, school: School, karim: dict[str, str]
) -> None:
    body = school.day((school.bahar, "present"))

    read = client.get(school.url(school.b), headers=karim, params={"date": TODAY})
    save = client.put(school.url(school.b), headers=karim, json=body)

    assert (read.status_code, error_code(read)) == (403, "out_of_scope")
    assert (save.status_code, error_code(save)) == (403, "out_of_scope")
    assert (
        client.get(school.url(school.a), headers=karim, params={"date": TODAY}).status_code == 200
    )


def test_a_teacher_without_a_staff_record_reaches_no_section(
    client: TestClient, headers: H, school: School
) -> None:
    response = client.put(
        school.url(school.a), headers=headers[Role.TEACHER], json=school.everyone_in_a()
    )

    assert error_code(response) == "out_of_scope"


# --- rule 28 ----------------------------------------------------------------------------------


def test_the_accountant_has_no_access(client: TestClient, headers: H, school: School) -> None:
    accountant = headers[Role.ACCOUNTANT]

    read = client.get(school.url(school.a), headers=accountant, params={"date": TODAY})
    save = client.put(school.url(school.a), headers=accountant, json=school.everyone_in_a())

    assert (read.status_code, save.status_code) == (403, 403)
    assert client.get(school.url(school.a), params={"date": TODAY}).status_code == 401


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"records": []}, "date"),
        (
            {"date": TODAY, "records": [{"enrollment_id": 1, "status": "asleep"}]},
            "records.0.status",
        ),
        ({"date": TODAY, "records": [], "extra": 1}, "extra"),
    ],
)
def test_malformed_requests_are_422(
    client: TestClient, school: School, body: dict[str, Any], field: str
) -> None:
    response = client.put(school.url(school.a), headers=school.registrar, json=body)

    assert response.status_code == 422
    assert field in {f for f, _ in field_codes(response)}


def test_a_date_is_required_to_read(client: TestClient, school: School) -> None:
    response = client.get(school.url(school.a), headers=school.registrar)

    assert response.status_code == 422


@pytest.mark.parametrize("method", ["get", "put"])
def test_unknown_sections_are_404(client: TestClient, school: School, method: str) -> None:
    response = client.request(
        method,
        "/api/v1/sections/9999/attendance",
        headers=school.registrar,
        params={"date": TODAY},
        json=school.everyone_in_a(),
    )

    assert response.status_code == 404
    assert error_code(response) == "not_found"
