"""Periods and timetables (P4-03)."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.permissions import Role
from app.modules.timetable.models import TimetableEntry
from tests.academics.helpers import Y1405, create_year, field_codes
from tests.auth.helpers import error_code

H = dict[Role, dict[str, str]]
PERIODS = "/api/v1/periods"


class School:
    """1405; Morning shift with Period 1, Period 2 and a break; Grade 7 sections A and B in the
    morning; MATH and DARI in the curriculum; A: MATH Karim, DARI Nasrin; B: MATH Karim."""

    def __init__(self, client: TestClient, headers: H) -> None:
        admin = self.admin = headers[Role.ADMIN]
        self.client = client
        self.year = create_year(client, admin, Y1405)
        self.morning = client.post("/api/v1/shifts", headers=admin, json={"name": "Morning"}).json()
        self.afternoon = client.post(
            "/api/v1/shifts", headers=admin, json={"name": "Afternoon"}
        ).json()
        grade = client.post(
            "/api/v1/grade-levels", headers=admin, json={"name": "Grade 7", "level_number": 7}
        ).json()

        def section(name: str) -> dict[str, Any]:
            body = {
                "academic_year_id": self.year["id"],
                "grade_level_id": grade["id"],
                "name": name,
                "gender": "mixed",
                "shift_id": self.morning["id"],
            }
            result: dict[str, Any] = client.post(
                "/api/v1/sections", headers=admin, json=body
            ).json()
            return result

        self.a, self.b = section("A"), section("B")

        def subject(name: str, code: str) -> dict[str, Any]:
            body = {"name": name, "code": code}
            result: dict[str, Any] = client.post(
                "/api/v1/subjects", headers=admin, json=body
            ).json()
            return result

        self.math, self.dari, self.art = (
            subject("Mathematics", "MATH"),
            subject("Dari", "DARI"),
            subject("Art", "ART"),
        )
        client.put(
            f"/api/v1/grade-levels/{grade['id']}/subjects",
            headers=admin,
            json=[
                {"subject_id": self.math["id"], "sort_order": 1},
                {"subject_id": self.dari["id"], "sort_order": 2},
            ],
        )

        def teacher(name: str) -> dict[str, Any]:
            body = {"first_name": name, "gender": "male", "staff_type": "teacher"}
            result: dict[str, Any] = client.post("/api/v1/staff", headers=admin, json=body).json()
            return result

        self.karim, self.nasrin, self.omid = teacher("Karim"), teacher("Nasrin"), teacher("Omid")
        self.assign(self.a, {self.math["id"]: self.karim["id"], self.dari["id"]: self.nasrin["id"]})
        self.assign(self.b, {self.math["id"]: self.karim["id"]})

        def period(name: str, start: str, end: str, **extra: Any) -> dict[str, Any]:
            body = {
                "shift_id": self.morning["id"],
                "name": name,
                "start_time": start,
                "end_time": end,
                **extra,
            }
            result: dict[str, Any] = client.post(PERIODS, headers=admin, json=body).json()
            return result

        self.p1 = period("Period 1", "07:30", "08:15")
        self.p2 = period("Period 2", "08:15", "09:00")
        self.brk = period("Break", "09:00", "09:15", is_break=True)
        self.evening = client.post(
            PERIODS,
            headers=admin,
            json={
                "shift_id": self.afternoon["id"],
                "name": "Afternoon 1",
                "start_time": "13:00",
                "end_time": "13:45",
            },
        ).json()

    def assign(self, section: dict[str, Any], plan: dict[int, int]) -> Any:
        body = [{"subject_id": s, "staff_id": t} for s, t in plan.items()]
        return self.client.put(
            f"/api/v1/sections/{section['id']}/assignments", headers=self.admin, json=body
        )

    def plan(
        self, section: dict[str, Any], cells: list[tuple[int, dict[str, Any], dict[str, Any]]]
    ) -> Any:
        body = [
            {"day_of_week": d, "period_id": p["id"], "subject_id": s["id"]} for d, p, s in cells
        ]
        return self.client.put(
            f"/api/v1/sections/{section['id']}/timetable", headers=self.admin, json=body
        )


@pytest.fixture
def school(client: TestClient, headers: H) -> School:
    return School(client, headers)


# --- periods ----------------------------------------------------------------------------------


def test_periods_are_listed_in_order_per_shift(
    client: TestClient, headers: H, school: School
) -> None:
    listed = client.get(
        PERIODS, headers=headers[Role.TEACHER], params={"shift_id": school.morning["id"]}
    ).json()

    assert [(p["name"], p["sort_order"], p["is_break"]) for p in listed["items"]] == [
        ("Period 1", 1, False),
        ("Period 2", 2, False),
        ("Break", 3, True),
    ]
    assert client.get(PERIODS, headers=headers[Role.TEACHER]).json()["total"] == 4


@pytest.mark.parametrize(
    ("start", "end", "status", "code"),
    [
        ("08:00", "08:30", 409, "date_overlap"),  # inside Period 1 and 2
        ("07:00", "10:00", 409, "date_overlap"),  # around all
        ("09:15", "10:00", 201, None),  # touching the break is fine
        ("10:00", "09:30", 422, "validation_error"),
    ],
)
def test_period_times_in_a_shift_may_not_overlap(
    client: TestClient,
    headers: H,
    school: School,
    start: str,
    end: str,
    status: int,
    code: str | None,
) -> None:
    response = client.post(
        PERIODS,
        headers=headers[Role.ADMIN],
        json={"shift_id": school.morning["id"], "name": "X", "start_time": start, "end_time": end},
    )

    assert response.status_code == status
    if code:
        assert error_code(response) == code


def test_the_same_times_in_another_shift_are_fine(
    client: TestClient, headers: H, school: School
) -> None:
    response = client.post(
        PERIODS,
        headers=headers[Role.ADMIN],
        json={
            "shift_id": school.afternoon["id"],
            "name": "Early",
            "start_time": "07:30",
            "end_time": "08:15",
        },
    )
    assert response.status_code == 201


def test_update_and_delete_a_period(client: TestClient, headers: H, school: School) -> None:
    url = f"{PERIODS}/{school.p2['id']}"
    assert (
        error_code(client.patch(url, headers=headers[Role.ADMIN], json={"start_time": "08:00"}))
        == "date_overlap"
    )
    assert (
        client.patch(url, headers=headers[Role.ADMIN], json={"name": "Second"}).json()["name"]
        == "Second"
    )
    school.plan(school.a, [(0, school.p2, school.math)])
    assert (
        error_code(client.patch(url, headers=headers[Role.ADMIN], json={"is_break": True}))
        == "has_dependents"
    )
    assert error_code(client.delete(url, headers=headers[Role.ADMIN])) == "has_dependents"
    assert (
        client.delete(f"{PERIODS}/{school.evening['id']}", headers=headers[Role.ADMIN]).status_code
        == 204
    )


# --- section timetable ------------------------------------------------------------------------


def test_plan_a_week_and_read_it_by_section_teacher_and_me(
    client: TestClient, headers: H, school: School
) -> None:
    response = school.plan(
        school.a,
        [(1, school.p1, school.dari), (0, school.p2, school.math), (0, school.p1, school.math)],
    )

    assert response.status_code == 200
    assert [
        (e["day_of_week"], e["period_name"], e["subject_code"], e["staff_name"])
        for e in response.json()
    ] == [
        (0, "Period 1", "MATH", "Karim"),
        (0, "Period 2", "MATH", "Karim"),
        (1, "Period 1", "DARI", "Nasrin"),
    ]
    week = client.get(
        f"/api/v1/sections/{school.a['id']}/timetable", headers=headers[Role.TEACHER]
    ).json()
    assert week["total"] == 3
    karim = client.get(
        f"/api/v1/staff/{school.karim['id']}/timetable", headers=headers[Role.TEACHER]
    ).json()
    assert [(e["section_name"], e["day_of_week"], e["period_name"]) for e in karim["items"]] == [
        ("A", 0, "Period 1"),
        ("A", 0, "Period 2"),
    ]
    mine = client.get("/api/v1/me/timetable", headers=headers[Role.TEACHER]).json()
    assert mine["total"] == 0  # this signed-in teacher has no staff record


def test_my_timetable(client: TestClient, headers: H, school: School) -> None:
    from tests.auth.helpers import bearer, login

    created = client.post(
        f"/api/v1/staff/{school.nasrin['id']}/user",
        headers=headers[Role.ADMIN],
        json={"username": "nasrin", "roles": ["teacher"]},
    ).json()
    school.plan(school.a, [(2, school.p1, school.dari)])
    token = login(client, "nasrin", created["temporary_password"]).json()["access_token"]
    client.post(
        "/api/v1/auth/change-password",
        headers=bearer(token),
        json={
            "current_password": created["temporary_password"],
            "new_password": "a-long-new-password-1",
        },
    )
    nasrin = bearer(login(client, "nasrin", "a-long-new-password-1").json()["access_token"])

    mine = client.get("/api/v1/me/timetable", headers=nasrin).json()

    assert [(e["day_of_week"], e["subject_code"]) for e in mine["items"]] == [(2, "DARI")]


@pytest.mark.parametrize(
    ("cell", "expected"),
    [
        ("day_off", ("0.day_of_week", "day_off")),  # Friday (6) is the default day off
        ("break", ("0.period_id", "break_period")),
        ("other_shift", ("0.period_id", "other_shift")),
        ("not_in_curriculum", ("0.subject_id", "not_in_curriculum")),
        ("no_teacher", ("0.subject_id", "no_teacher")),
        ("unknown_period", ("0.period_id", "not_found")),
    ],
)
def test_cells_are_refused_with_a_field_level_reason(
    client: TestClient, headers: H, school: School, cell: str, expected: tuple[str, str]
) -> None:
    school.plan(school.b, [(0, school.p1, school.math)])
    item = {
        "day_off": {
            "day_of_week": 6,
            "period_id": school.p1["id"],
            "subject_id": school.math["id"],
        },
        "break": {"day_of_week": 0, "period_id": school.brk["id"], "subject_id": school.math["id"]},
        "other_shift": {
            "day_of_week": 0,
            "period_id": school.evening["id"],
            "subject_id": school.math["id"],
        },
        "not_in_curriculum": {
            "day_of_week": 0,
            "period_id": school.p1["id"],
            "subject_id": school.art["id"],
        },
        "no_teacher": {
            "day_of_week": 0,
            "period_id": school.p1["id"],
            "subject_id": school.dari["id"],
        },
        "unknown_period": {"day_of_week": 0, "period_id": 9999, "subject_id": school.math["id"]},
    }[cell]

    response = client.put(
        f"/api/v1/sections/{school.b['id']}/timetable", headers=headers[Role.ADMIN], json=[item]
    )

    assert response.status_code == 422
    assert expected in field_codes(response)
    week = client.get(
        f"/api/v1/sections/{school.b['id']}/timetable", headers=headers[Role.ADMIN]
    ).json()
    assert week["total"] == 1  # unchanged


def test_a_slot_twice_is_refused(client: TestClient, headers: H, school: School) -> None:
    response = school.plan(school.a, [(0, school.p1, school.math), (0, school.p1, school.dari)])
    assert field_codes(response) == {("1.period_id", "duplicate")}


def test_a_teacher_clash_is_409_and_nothing_is_saved(
    client: TestClient, headers: H, school: School, db_session: Session
) -> None:
    school.plan(school.a, [(0, school.p1, school.math)])  # Karim in A on Saturday, period 1

    response = school.plan(school.b, [(0, school.p2, school.math), (0, school.p1, school.math)])

    assert response.status_code == 409
    assert error_code(response) == "timetable_conflict"
    assert response.json()["error"]["details"]["conflicts"] == [
        {
            "day_of_week": 0,
            "period_id": school.p1["id"],
            "section_id": school.a["id"],
            "section_name": "Grade 7 A",
            "staff_id": school.karim["id"],
        }
    ]
    stored = db_session.scalar(
        select(func.count())
        .select_from(TimetableEntry)
        .where(TimetableEntry.section_id == school.b["id"])
    )
    assert stored == 0


def test_replacing_a_week_frees_its_old_slots(
    client: TestClient, headers: H, school: School
) -> None:
    school.plan(school.a, [(0, school.p1, school.math)])
    assert school.plan(school.a, [(0, school.p2, school.math)]).status_code == 200

    assert school.plan(school.b, [(0, school.p1, school.math)]).status_code == 200


# --- teaching assignments and the timetable ---------------------------------------------------


def test_changing_a_teacher_moves_their_lessons(
    client: TestClient, headers: H, school: School
) -> None:
    school.plan(school.a, [(0, school.p1, school.math), (1, school.p1, school.dari)])

    response = school.assign(
        school.a, {school.math["id"]: school.omid["id"], school.dari["id"]: school.nasrin["id"]}
    )

    assert response.status_code == 200
    week = client.get(
        f"/api/v1/sections/{school.a['id']}/timetable", headers=headers[Role.ADMIN]
    ).json()["items"]
    assert [(e["subject_code"], e["staff_name"]) for e in week] == [
        ("MATH", "Omid"),
        ("DARI", "Nasrin"),
    ]


def test_a_reassignment_clash_lists_the_clashes(
    client: TestClient, headers: H, school: School
) -> None:
    school.plan(school.a, [(0, school.p1, school.dari)])  # Nasrin teaches A on Saturday, period 1
    school.plan(school.b, [(0, school.p1, school.math)])  # Karim teaches B on Saturday, period 1

    # Giving B's MATH to Nasrin would put her in A and B at once.
    refused = school.assign(school.b, {school.math["id"]: school.nasrin["id"]})

    assert refused.status_code == 409
    assert error_code(refused) == "timetable_conflict"
    assert [
        (c["section_name"], c["day_of_week"])
        for c in refused.json()["error"]["details"]["conflicts"]
    ] == [("Grade 7 A", 0)]
    kept = client.get(
        f"/api/v1/sections/{school.b['id']}/assignments", headers=headers[Role.ADMIN]
    ).json()["items"]
    assert [a["staff_name"] for a in kept] == ["Karim"]


def test_a_subject_in_the_timetable_keeps_a_teacher(
    client: TestClient, headers: H, school: School
) -> None:
    school.plan(school.a, [(1, school.p1, school.dari)])

    refused = school.assign(school.a, {school.math["id"]: school.karim["id"]})  # DARI dropped

    assert refused.status_code == 409
    assert error_code(refused) == "in_timetable"
    assert refused.json()["error"]["details"]["subject_ids"] == [school.dari["id"]]


# --- rule 28 ----------------------------------------------------------------------------------


@pytest.mark.parametrize("role", [Role.ACCOUNTANT, Role.TEACHER])
def test_changes_need_timetable_manage(
    client: TestClient, headers: H, school: School, role: Role
) -> None:
    body = {"shift_id": None, "name": "X", "start_time": "06:00", "end_time": "06:30"}
    assert client.post(PERIODS, headers=headers[role], json=body).status_code == 403
    assert (
        client.patch(
            f"{PERIODS}/{school.p1['id']}", headers=headers[role], json={"name": "Y"}
        ).status_code
        == 403
    )
    assert client.delete(f"{PERIODS}/{school.p1['id']}", headers=headers[role]).status_code == 403
    assert (
        client.put(
            f"/api/v1/sections/{school.a['id']}/timetable", headers=headers[role], json=[]
        ).status_code
        == 403
    )


def test_reading_needs_timetable_read(client: TestClient, headers: H, school: School) -> None:
    accountant = headers[Role.ACCOUNTANT]
    assert client.get(PERIODS, headers=accountant).status_code == 403
    assert (
        client.get(f"/api/v1/sections/{school.a['id']}/timetable", headers=accountant).status_code
        == 403
    )
    assert client.get(PERIODS).status_code == 401


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("get", f"{PERIODS}/9999", None),
        ("patch", f"{PERIODS}/9999", {"name": "x"}),
        ("delete", f"{PERIODS}/9999", None),
        ("get", "/api/v1/sections/9999/timetable", None),
        ("put", "/api/v1/sections/9999/timetable", []),
        ("get", "/api/v1/staff/9999/timetable", None),
    ],
)
def test_unknown_ids_are_404(
    client: TestClient, headers: H, method: str, path: str, body: Any
) -> None:
    response = client.request(method, path, headers=headers[Role.ADMIN], json=body)

    assert response.status_code == 404
    assert error_code(response) == "not_found"
