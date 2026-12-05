"""A school with exams and marks, shared by the marks and results tests."""

from typing import Any

from fastapi.testclient import TestClient

from app.core.permissions import Role
from tests.academics.helpers import Y1405, create_year
from tests.students.helpers import admit

H = dict[Role, dict[str, str]]


class School:
    """1405: Grade 7 A and B; curriculum MATH then DARI; Karim (user `karim`) teaches MATH in
    7A, Nasrin teaches DARI in 7A; Ali and Zahra in 7A, Bahar in 7B; an open midterm (40)."""

    def __init__(self, client: TestClient, headers: H) -> None:
        admin = self.admin = headers[Role.ADMIN]
        registrar = headers[Role.REGISTRAR]
        self.client = client
        year = create_year(client, admin, Y1405)
        grade = client.post(
            "/api/v1/grade-levels", headers=admin, json={"name": "Grade 7", "level_number": 7}
        ).json()

        def section(name: str) -> dict[str, Any]:
            body = {
                "academic_year_id": year["id"],
                "grade_level_id": grade["id"],
                "name": name,
                "gender": "mixed",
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

        self.math, self.dari = subject("Mathematics", "MATH"), subject("Dari", "DARI")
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

        karim, nasrin = teacher("Karim"), teacher("Nasrin")
        client.post(
            f"/api/v1/staff/{karim['id']}/user",
            headers=admin,
            json={"username": "karim", "roles": ["teacher"]},
        )
        client.put(
            f"/api/v1/sections/{self.a['id']}/assignments",
            headers=admin,
            json=[
                {"subject_id": self.math["id"], "staff_id": karim["id"]},
                {"subject_id": self.dari["id"], "staff_id": nasrin["id"]},
            ],
        )

        def enroll(name: str, sec: dict[str, Any]) -> dict[str, Any]:
            student = admit(client, registrar, first_name=name)
            result: dict[str, Any] = client.post(
                "/api/v1/enrollments",
                headers=registrar,
                json={"student_id": student["id"], "section_id": sec["id"]},
            ).json()
            return result

        self.ali, self.zahra = enroll("Ali", self.a), enroll("Zahra", self.a)
        self.bahar = enroll("Bahar", self.b)
        self.exam = client.post(
            "/api/v1/exams",
            headers=admin,
            json={"academic_year_id": year["id"], "name": "Midterm", "kind": "midterm"},
        ).json()
        client.post(f"/api/v1/exams/{self.exam['id']}/open", headers=admin)

    def sheets(self, user: dict[str, str], section: dict[str, Any]) -> Any:
        return self.client.get(
            f"/api/v1/exams/{self.exam['id']}/mark-sheets",
            headers=user,
            params={"section_id": section["id"]},
        )

    def sheet_of(self, subject: dict[str, Any]) -> dict[str, Any]:
        """The 7A sheet of `subject` (created through the admin's listing)."""
        listed = self.sheets(self.admin, self.a).json()["sheets"]
        result: dict[str, Any] = next(s for s in listed if s["subject_id"] == subject["id"])
        return result

    def enter(self, user: dict[str, str], sheet: dict[str, Any], *marks: dict[str, Any]) -> Any:
        return self.client.put(
            f"/api/v1/mark-sheets/{sheet['id']}/marks", headers=user, json=list(marks)
        )

    def post(
        self, user: dict[str, str], sheet: dict[str, Any], action: str, body: Any = None
    ) -> Any:
        return self.client.post(
            f"/api/v1/mark-sheets/{sheet['id']}/{action}", headers=user, json=body
        )


def mark(
    enrollment: dict[str, Any], value: int | None = None, absent: bool = False
) -> dict[str, Any]:
    return {"enrollment_id": enrollment["id"], "marks_obtained": value, "is_absent": absent}
