"""Staff attendance (P5-03)."""

from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.audit import AuditLog
from app.core.permissions import Role
from app.modules.attendance.models import StaffAttendance
from app.modules.staff.models import Staff
from tests.academics.helpers import Y1405, create_year, field_codes
from tests.auth.helpers import bearer, error_code, login

H = dict[Role, dict[str, str]]
DAY = "/api/v1/staff-attendance"
TODAY = "2026-10-14"


class Staffroom:
    """1405. Karim and Nasrin are active; Omid is on leave; Lina left on 10 October; Hamid was
    hired on 13 October. Today is 14 October 2026."""

    def __init__(self, client: TestClient, headers: H, set_now: Callable[[datetime], None]) -> None:
        set_now(datetime(2026, 10, 10, 6, 0, tzinfo=UTC))
        admin = bearer(login(client, "as-admin").json()["access_token"])
        create_year(client, admin, Y1405)

        def staff(first: str, **extra: Any) -> dict[str, Any]:
            body = {"first_name": first, "gender": "male", "staff_type": "teacher", **extra}
            response = client.post("/api/v1/staff", headers=admin, json=body)
            assert response.status_code == 201, response.text
            result: dict[str, Any] = response.json()
            return result

        self.karim = staff("Karim", hire_date="2024-03-21")
        self.nasrin = staff("Nasrin", gender="female")
        self.omid = staff("Omid", staff_type="support")
        self.lina = staff("Lina", gender="female", staff_type="administrative")
        client.post(
            f"/api/v1/staff/{self.omid['id']}/status", headers=admin, json={"status": "on_leave"}
        )
        client.post(
            f"/api/v1/staff/{self.lina['id']}/status", headers=admin, json={"status": "left"}
        )
        set_now(datetime(2026, 10, 14, 6, 0, tzinfo=UTC))
        self.registrar = bearer(login(client, "as-registrar").json()["access_token"])
        self.admin = bearer(login(client, "as-admin").json()["access_token"])
        hamid = client.post(
            "/api/v1/staff",
            headers=self.admin,
            json={
                "first_name": "Hamid",
                "gender": "male",
                "staff_type": "support",
                "hire_date": "2026-10-13",
            },
        )
        self.hamid = hamid.json()

    def body(self, *records: tuple[dict[str, Any], str], date: str = TODAY) -> dict[str, Any]:
        return {"date": date, "records": [{"staff_id": s["id"], "status": st} for s, st in records]}

    def everyone(self, status: str = "present", date: str = TODAY) -> dict[str, Any]:
        return self.body(
            (self.karim, status), (self.nasrin, status), (self.hamid, status), date=date
        )


@pytest.fixture
def room(client: TestClient, headers: H, frozen_clock: Callable[[datetime], None]) -> Staffroom:
    return Staffroom(client, headers, frozen_clock)


def names(day: dict[str, Any]) -> list[tuple[str, bool]]:
    return [(s["first_name"], s["expected"]) for s in day["staff"]]


# --- who is expected --------------------------------------------------------------------------


def test_a_day_lists_who_may_be_recorded(client: TestClient, room: Staffroom) -> None:
    response = client.get(DAY, headers=room.registrar, params={"date": TODAY})

    assert response.status_code == 200, response.text
    day = response.json()
    assert (day["taken"], day["marked_by"], day["is_day_off"]) == (False, None, False)
    # Lina has left; Omid is on leave (may be recorded, not expected).
    assert names(day) == [("Hamid", True), ("Karim", True), ("Nasrin", True), ("Omid", False)]


def test_before_she_left_and_before_he_was_hired(client: TestClient, room: Staffroom) -> None:
    day = client.get(DAY, headers=room.registrar, params={"date": "2026-10-09"}).json()

    assert names(day) == [("Karim", True), ("Lina", True), ("Nasrin", True), ("Omid", False)]


def test_leaving_and_returning_sets_and_clears_left_on(
    client: TestClient, room: Staffroom, db_session: Session
) -> None:
    lina = db_session.get_one(Staff, room.lina["id"])
    assert lina.left_on == date(2026, 10, 10)

    client.post(
        f"/api/v1/staff/{room.lina['id']}/status", headers=room.admin, json={"status": "active"}
    )

    db_session.refresh(lina)
    assert lina.left_on is None


# --- saving -----------------------------------------------------------------------------------


def test_save_a_day_and_read_it_back(
    client: TestClient, room: Staffroom, db_session: Session
) -> None:
    body = room.body(
        (room.karim, "present"), (room.nasrin, "late"), (room.hamid, "absent"), (room.omid, "leave")
    )

    response = client.put(DAY, headers=room.registrar, json=body)

    assert response.status_code == 200, response.text
    day = response.json()
    assert day["taken"] is True
    assert day["marked_by"] is not None
    assert [(s["first_name"], s["status"]) for s in day["staff"]] == [
        ("Hamid", "absent"),
        ("Karim", "present"),
        ("Nasrin", "late"),
        ("Omid", "leave"),
    ]
    entry = db_session.scalars(
        select(AuditLog).where(AuditLog.entity_type == "staff_attendance")
    ).one()
    assert (
        entry.summary
        == "Took staff attendance for 2026-10-14: 1 present, 1 absent, 1 late, 1 leave"
    )


def test_saving_twice_updates(client: TestClient, room: Staffroom, db_session: Session) -> None:
    client.put(DAY, headers=room.registrar, json=room.everyone())
    changed = room.body((room.karim, "present"), (room.nasrin, "sick"), (room.hamid, "present"))

    response = client.put(DAY, headers=room.registrar, json=changed)

    assert response.status_code == 200
    stored = db_session.scalar(
        select(func.count())
        .select_from(StaffAttendance)
        .where(StaffAttendance.date == date(2026, 10, 14))
    )
    assert stored == 3
    entries = db_session.scalars(
        select(AuditLog).where(AuditLog.entity_type == "staff_attendance").order_by(AuditLog.id)
    ).all()
    assert [e.action for e in entries] == ["create", "update"]
    assert entries[1].summary == "Updated staff attendance for 2026-10-14: 1 status(es) changed"


def test_every_active_staff_member_is_needed(client: TestClient, room: Staffroom) -> None:
    response = client.put(DAY, headers=room.registrar, json=room.body((room.karim, "present")))

    assert response.status_code == 422
    assert ("records", "missing") in field_codes(response)
    missing = response.json()["error"]["details"]["missing"]
    assert [m["name"] for m in missing] == ["Hamid", "Nasrin"]


def test_staff_who_left_or_twice_are_refused(client: TestClient, room: Staffroom) -> None:
    body = room.everyone()
    body["records"] += [
        {"staff_id": room.lina["id"], "status": "present"},
        {"staff_id": room.karim["id"], "status": "absent"},
        {"staff_id": 9999, "status": "present"},
    ]

    response = client.put(DAY, headers=room.registrar, json=body)

    assert field_codes(response) == {
        ("records.3.staff_id", "not_expected"),
        ("records.4.staff_id", "duplicate"),
        ("records.5.staff_id", "not_expected"),
    }


def test_a_future_date_is_refused(client: TestClient, room: Staffroom) -> None:
    response = client.put(DAY, headers=room.registrar, json=room.everyone(date="2026-10-15"))

    assert ("date", "in_future") in field_codes(response)


# --- register and summary ---------------------------------------------------------------------


def test_the_monthly_register(client: TestClient, room: Staffroom) -> None:
    client.put(
        DAY,
        headers=room.registrar,
        json=room.body(
            (room.karim, "absent"),
            (room.nasrin, "present"),
            (room.lina, "present"),
            date="2026-10-07",
        ),
    )
    client.put(DAY, headers=room.registrar, json=room.everyone())

    response = client.get(
        f"{DAY}/register", headers=room.registrar, params={"year": 1405, "month": 7}
    )

    assert response.status_code == 200, response.text
    reg = response.json()
    assert (reg["start_date"], reg["end_date"], len(reg["days"])) == (
        "2026-09-23",
        "2026-10-22",
        30,
    )
    assert [d["date"] for d in reg["days"] if d["taken"]] == ["2026-10-07", TODAY]
    rows = {s["first_name"]: s for s in reg["staff"]}
    assert set(rows) == {"Hamid", "Karim", "Lina", "Nasrin", "Omid"}
    assert (rows["Karim"]["days_taken"], rows["Karim"]["absence_percent_x100"]) == (2, 5000)
    assert rows["Lina"]["totals"]["present"] == 1
    index = [d["date"] for d in reg["days"]].index("2026-10-07")
    assert rows["Hamid"]["statuses"][index] is None  # not hired yet


def test_a_staff_summary_counts_each_month(client: TestClient, room: Staffroom) -> None:
    client.put(DAY, headers=room.registrar, json=room.everyone("late"))

    response = client.get(
        f"/api/v1/staff/{room.karim['id']}/attendance/summary", headers=room.registrar
    )

    assert response.status_code == 200, response.text
    data = response.json()
    assert len(data["months"]) == 12
    assert (data["months"][6]["late"], data["days_taken"], data["absence_percent_x100"]) == (
        1,
        1,
        0,
    )


# --- rule 28 ----------------------------------------------------------------------------------


@pytest.mark.parametrize("role", [Role.TEACHER, Role.ACCOUNTANT])
def test_staff_attendance_needs_its_permission(
    client: TestClient, room: Staffroom, role: Role, db_session: Session
) -> None:
    from tests.factories import make_user

    make_user(db_session, username=f"late-{role.value}", roles=[role])
    user = bearer(login(client, f"late-{role.value}").json()["access_token"])

    assert client.get(DAY, headers=user, params={"date": TODAY}).status_code == 403
    assert client.put(DAY, headers=user, json=room.everyone()).status_code == 403
    register = client.get(f"{DAY}/register", headers=user, params={"year": 1405, "month": 7})
    assert register.status_code == 403
    summary = client.get(f"/api/v1/staff/{room.karim['id']}/attendance/summary", headers=user)
    assert summary.status_code == 403
    assert client.get(DAY, params={"date": TODAY}).status_code == 401


def test_bad_requests_are_422(client: TestClient, room: Staffroom) -> None:
    assert client.get(DAY, headers=room.registrar).status_code == 422
    register = client.get(
        f"{DAY}/register", headers=room.registrar, params={"year": 1405, "month": 13}
    )
    assert register.status_code == 422
    bad = client.put(
        DAY,
        headers=room.registrar,
        json={"date": TODAY, "records": [{"staff_id": 1, "status": "asleep"}]},
    )
    assert bad.status_code == 422
    assert "records.0.status" in {field for field, _ in field_codes(bad)}


def test_unknown_staff_or_year_summary_is_404(client: TestClient, room: Staffroom) -> None:
    unknown = client.get("/api/v1/staff/9999/attendance/summary", headers=room.registrar)
    other_year = client.get(
        f"/api/v1/staff/{room.karim['id']}/attendance/summary",
        headers=room.registrar,
        params={"academic_year_id": 999},
    )

    assert (unknown.status_code, error_code(unknown)) == (404, "not_found")
    assert other_year.status_code == 404
