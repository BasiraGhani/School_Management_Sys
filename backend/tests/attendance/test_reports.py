"""Attendance registers and summaries (P5-02). The school is set up in conftest.py."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.core.permissions import Role
from app.modules.attendance.reports import absence_percent_x100, percent_x100
from app.modules.enrollments.models import Enrollment
from tests.attendance.conftest import TODAY, H, School
from tests.auth.helpers import error_code
from tests.students.helpers import admit

# Mehr (month 7) of 1405 is 23 September to 22 October 2026.
MEHR = {"year": 1405, "month": 7}
TAKEN = ["2026-10-03", "2026-10-05", "2026-10-06", "2026-10-07", "2026-10-12", "2026-10-13", TODAY]


def take_attendance(client: TestClient, school: School) -> None:
    """Ali absent on 5 October and late on 6 October; Omid (joined 12 October) absent on 12
    October; everyone else present."""
    special = {
        ("2026-10-05", "ali"): "absent",
        ("2026-10-06", "ali"): "late",
        ("2026-10-12", "omid"): "absent",
    }
    for date in TAKEN:
        people = [("ali", school.ali), ("zahra", school.zahra)]
        if date >= "2026-10-12":
            people.append(("omid", school.omid))
        body = school.day(
            *((e, special.get((date, name), "present")) for name, e in people), date=date
        )
        response = client.put(school.url(school.a), headers=school.registrar, json=body)
        assert response.status_code == 200, response.text


@pytest.fixture
def taken(client: TestClient, school: School) -> School:
    take_attendance(client, school)
    return school


def register(client: TestClient, school: School, section: dict[str, Any], **params: Any) -> Any:
    return client.get(
        f"/api/v1/sections/{section['id']}/attendance/register",
        headers=school.registrar,
        params={**MEHR, **params},
    )


# --- percentages ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("absent", "taken", "expected"),
    [(0, 0, 0), (0, 7, 0), (1, 7, 1429), (1, 3, 3333), (2, 3, 6667), (1, 32, 313), (5, 5, 10000)],
)
def test_percentages_are_hundredths_rounded_half_up(absent: int, taken: int, expected: int) -> None:
    assert percent_x100(absent, taken) == expected


def test_absence_percent_of_an_enrollment(taken: School, db_session: Session) -> None:
    def of(e: dict[str, Any]) -> int:
        return absence_percent_x100(db_session, db_session.get_one(Enrollment, e["id"]))

    assert (of(taken.ali), of(taken.zahra), of(taken.omid), of(taken.bahar)) == (1429, 0, 3333, 0)


# --- monthly register -------------------------------------------------------------------------


def test_a_jalali_month_covers_exactly_its_gregorian_dates(
    client: TestClient, taken: School
) -> None:
    response = register(client, taken, taken.a)

    assert response.status_code == 200, response.text
    reg = response.json()
    assert (reg["calendar"], reg["start_date"], reg["end_date"]) == (
        "jalali",
        "2026-09-23",
        "2026-10-22",
    )
    days = reg["days"]
    assert len(days) == 30
    assert (days[0]["date"], days[0]["day"]) == ("2026-09-23", 1)
    assert (days[-1]["date"], days[-1]["day"]) == ("2026-10-22", 30)
    assert [d["date"] for d in days if d["taken"]] == TAKEN
    assert all(d["is_day_off"] == (d["weekday"] == 6) for d in days)


def test_the_register_lists_statuses_and_totals(client: TestClient, taken: School) -> None:
    reg = register(client, taken, taken.a).json()
    index = {d["date"]: i for i, d in enumerate(reg["days"])}
    ali, zahra, _ = reg["students"]

    assert [s["first_name"] for s in reg["students"]] == ["Ali", "Zahra", "Omid"]
    assert ali["statuses"][index["2026-10-05"]] == "absent"
    assert ali["statuses"][index["2026-10-06"]] == "late"
    assert ali["statuses"][index["2026-10-04"]] is None  # not taken
    assert ali["totals"] == {"present": 5, "absent": 1, "late": 1, "sick": 0, "leave": 0}
    assert (ali["days_taken"], ali["absence_percent_x100"]) == (7, 1429)
    assert (zahra["days_taken"], zahra["absence_percent_x100"]) == (7, 0)


def test_a_student_who_joined_mid_month_has_blanks_before(
    client: TestClient, taken: School
) -> None:
    reg = register(client, taken, taken.a).json()
    omid = reg["students"][2]
    joined = next(i for i, d in enumerate(reg["days"]) if d["date"] == "2026-10-12")

    assert omid["enrolled_on"] == "2026-10-12"
    assert all(s is None for s in omid["statuses"][:joined])
    assert omid["statuses"][joined : joined + 3] == ["absent", "present", "present"]
    # Days taken before he joined do not count: 1 absence in 3 days, not in 7.
    assert (omid["days_taken"], omid["absence_percent_x100"]) == (3, 3333)


def test_another_month_is_empty_but_lists_the_students(client: TestClient, taken: School) -> None:
    reg = register(client, taken, taken.a, month=8).json()  # Aban: 23 October to 21 November

    assert reg["start_date"] == "2026-10-23"
    assert not any(d["taken"] for d in reg["days"])
    assert [s["days_taken"] for s in reg["students"]] == [0, 0, 0]


def test_the_register_takes_a_bounded_number_of_queries(
    client: TestClient, headers: H, school: School, db_session: Session
) -> None:
    big = school.section("C", school.year)
    enrollments = [school.enroll(f"Student {n}", big, "2026-09-01") for n in range(45)]
    for date in ("2026-10-12", "2026-10-13", TODAY):
        body = school.day(*((e, "present") for e in enrollments), date=date)
        assert client.put(school.url(big), headers=school.registrar, json=body).status_code == 200

    def statements_for(section: dict[str, Any]) -> int:
        seen: list[str] = []

        def count(*args: Any) -> None:
            seen.append(args[2])

        db_session.expire_all()
        engine = db_session.get_bind()
        event.listen(engine, "before_cursor_execute", count)
        try:
            response = register(client, school, section)
        finally:
            event.remove(engine, "before_cursor_execute", count)
        assert response.status_code == 200
        return len(seen)

    small, large = statements_for(school.b), statements_for(big)
    assert large == small  # the same work for 1 student or 45
    assert large <= 20


@pytest.mark.parametrize("params", [{"month": 13}, {"month": 0}, {"year": 0}])
def test_a_month_that_does_not_exist_is_422(
    client: TestClient, school: School, params: dict[str, int]
) -> None:
    assert register(client, school, school.a, **params).status_code == 422


def test_a_teacher_reads_the_register_of_their_sections_only(
    client: TestClient, taken: School, karim: dict[str, str]
) -> None:
    def get(section: dict[str, Any]) -> Any:
        return client.get(
            f"/api/v1/sections/{section['id']}/attendance/register", headers=karim, params=MEHR
        )

    assert get(taken.a).status_code == 200
    assert error_code(get(taken.b)) == "out_of_scope"


# --- one student's year -----------------------------------------------------------------------


def summary(client: TestClient, user: dict[str, str], student_id: int, **params: Any) -> Any:
    return client.get(
        f"/api/v1/students/{student_id}/attendance/summary", headers=user, params=params
    )


def test_a_student_summary_counts_each_month(client: TestClient, taken: School) -> None:
    response = summary(client, taken.registrar, taken.ali["student_id"])

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["enrollment_id"] == taken.ali["id"]
    assert [(m["year"], m["month"]) for m in data["months"]] == [(1405, m) for m in range(1, 13)]
    mehr = data["months"][6]
    assert (mehr["days_taken"], mehr["present"], mehr["absent"], mehr["late"]) == (7, 5, 1, 1)
    assert sum(m["days_taken"] for m in data["months"]) == 7
    assert data["totals"]["absent"] == 1
    assert (data["days_taken"], data["absence_percent_x100"]) == (7, 1429)


def test_a_student_not_enrolled_that_year_has_an_empty_summary(
    client: TestClient, headers: H, taken: School
) -> None:
    other = admit(client, taken.registrar, first_name="Nobody")

    data = summary(client, taken.registrar, other["id"]).json()

    assert data["enrollment_id"] is None
    assert (data["days_taken"], data["absence_percent_x100"]) == (0, 0)


def test_a_teacher_sees_the_summary_of_their_students_only(
    client: TestClient, taken: School, karim: dict[str, str]
) -> None:
    assert summary(client, karim, taken.ali["student_id"]).status_code == 200
    assert error_code(summary(client, karim, taken.bahar["student_id"])) == "out_of_scope"


def test_a_summary_for_an_unknown_student_or_year_is_404(client: TestClient, taken: School) -> None:
    assert summary(client, taken.registrar, 9999).status_code == 404
    unknown_year = summary(client, taken.registrar, taken.ali["student_id"], academic_year_id=999)
    assert unknown_year.status_code == 404


# --- one day across the school ----------------------------------------------------------------


def daily(client: TestClient, user: dict[str, str], date: str = TODAY) -> Any:
    return client.get("/api/v1/attendance/daily-summary", headers=user, params={"date": date})


def test_the_daily_summary_shows_every_section(client: TestClient, taken: School) -> None:
    response = daily(client, taken.registrar, "2026-10-12")

    assert response.status_code == 200, response.text
    page = response.json()
    assert page["total"] == 2
    a, b = page["items"]
    assert (a["section_name"], a["taken"], a["on_roll"]) == ("A", True, 3)
    assert a["counts"] == {"present": 2, "absent": 1, "late": 0, "sick": 0, "leave": 0}
    assert a["taken_by"] is not None
    assert (b["section_name"], b["taken"], b["on_roll"], b["taken_by"]) == ("B", False, 1, None)
    assert sum(b["counts"].values()) == 0


def test_a_teacher_sees_only_their_sections_in_the_daily_summary(
    client: TestClient, taken: School, karim: dict[str, str]
) -> None:
    page = daily(client, karim).json()

    assert [s["section_name"] for s in page["items"]] == ["A"]


def test_a_day_outside_every_year_has_no_sections(client: TestClient, taken: School) -> None:
    page = daily(client, taken.registrar, "2030-01-01").json()

    assert (page["total"], page["items"]) == (0, [])


# --- rule 28 ----------------------------------------------------------------------------------


def test_the_accountant_reads_none_of_it(client: TestClient, headers: H, school: School) -> None:
    accountant = headers[Role.ACCOUNTANT]

    assert register(client, school, school.a).status_code == 200  # the registrar may
    reg = client.get(
        f"/api/v1/sections/{school.a['id']}/attendance/register", headers=accountant, params=MEHR
    )
    assert reg.status_code == 403
    assert summary(client, accountant, school.ali["student_id"]).status_code == 403
    assert daily(client, accountant).status_code == 403


def test_query_parameters_are_required(client: TestClient, school: School) -> None:
    reg = client.get(
        f"/api/v1/sections/{school.a['id']}/attendance/register", headers=school.registrar
    )
    day = client.get("/api/v1/attendance/daily-summary", headers=school.registrar)

    assert (reg.status_code, day.status_code) == (422, 422)


def test_an_unknown_section_has_no_register(client: TestClient, school: School) -> None:
    response = client.get(
        "/api/v1/sections/9999/attendance/register", headers=school.registrar, params=MEHR
    )

    assert response.status_code == 404
