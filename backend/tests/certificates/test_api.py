"""Certificates (P8-02). Today is 14 Oct 2026 (22 Mizan 1405)."""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import AuditAction, AuditLog
from app.core.permissions import Role
from tests.academics.helpers import Y1405, create_year, field_codes
from tests.auth.helpers import error_code
from tests.students.helpers import admit

H = dict[Role, dict[str, str]]
NOW = datetime(2026, 10, 14, 6, 0, tzinfo=UTC)
TEMPLATES = "/api/v1/settings/certificate-templates"


class Office:
    def __init__(self, client: TestClient, headers: H) -> None:
        self.client = client
        self.admin = headers[Role.ADMIN]
        self.registrar = headers[Role.REGISTRAR]
        year = create_year(client, self.admin, Y1405)
        grade = client.post(
            "/api/v1/grade-levels", headers=self.admin, json={"name": "Grade 7", "level_number": 7}
        ).json()
        self.section = client.post(
            "/api/v1/sections",
            headers=self.admin,
            json={
                "academic_year_id": year["id"],
                "grade_level_id": grade["id"],
                "name": "A",
                "gender": "mixed",
            },
        ).json()
        client.put(
            "/api/v1/settings",
            headers=self.admin,
            json={"school_name": "Sayeq High School"},
        )
        self.ali = self.enroll(first_name="Ali", father_name="Karim")

    def enroll(self, **student: Any) -> dict[str, Any]:
        s = admit(self.client, self.registrar, **student)
        response = self.client.post(
            "/api/v1/enrollments",
            headers=self.registrar,
            json={
                "student_id": s["id"],
                "section_id": self.section["id"],
                "enrolled_on": "2026-04-01",
            },
        )
        assert response.status_code == 201, response.text
        return s

    def issue(self, student: dict[str, Any], kind: str = "enrollment", language: str = "en") -> Any:
        return self.client.post(
            f"/api/v1/students/{student['id']}/certificates",
            headers=self.registrar,
            json={"kind": kind, "language": language},
        )


@pytest.fixture
def office(client: TestClient, headers: H, frozen_clock: Callable[[datetime], None]) -> Office:
    frozen_clock(NOW)
    return Office(client, headers)


# --- templates --------------------------------------------------------------------------------


def test_the_templates_start_with_a_text_in_every_language(
    client: TestClient, office: Office
) -> None:
    templates = client.get(TEMPLATES, headers=office.admin).json()

    assert templates["number_format"] == "CRT-{year}-{seq:05d}"
    for kind in ("enrollment", "leaving"):
        assert set(templates[kind]) == {"en", "fa", "ps"}
        assert "{{student_name}}" in templates[kind]["fa"]


def test_unknown_placeholders_are_refused_on_save(client: TestClient, office: Office) -> None:
    templates = client.get(TEMPLATES, headers=office.admin).json()
    templates["enrollment"]["fa"] = "{{student_name}} {{nickname}}"
    templates["leaving"]["en"] = "{{ student_name }} left on {{left_on}}."

    response = client.put(TEMPLATES, headers=office.admin, json=templates)

    assert response.status_code == 422
    assert field_codes(response) == {("enrollment.fa", "unknown_placeholder")}


def test_saved_templates_are_used_and_audited(
    client: TestClient, office: Office, db_session: Session
) -> None:
    templates = client.get(TEMPLATES, headers=office.admin).json()
    templates["enrollment"]["en"] = "{{ student_name }} ({{admission_no}}) is in {{class}}."
    templates["number_format"] = "EC-{seq:03d}"

    saved = client.put(TEMPLATES, headers=office.admin, json=templates)
    issued = office.issue(office.ali).json()

    assert saved.status_code == 200, saved.text
    assert issued["certificate_no"] == "EC-001"
    assert issued["body"] == f"Ali ({office.ali['admission_no']}) is in Grade 7 A."
    log = db_session.scalars(
        select(AuditLog).where(
            AuditLog.entity_type == "settings", AuditLog.action == AuditAction.UPDATE
        )
    ).all()
    assert any("certificate templates" in entry.summary for entry in log)


def test_only_admins_edit_templates(client: TestClient, headers: H, office: Office) -> None:
    for role in (Role.REGISTRAR, Role.ACCOUNTANT, Role.TEACHER):
        assert client.get(TEMPLATES, headers=headers[role]).status_code == 403


# --- issuing ----------------------------------------------------------------------------------


def test_an_enrollment_certificate_in_dari(
    client: TestClient, office: Office, db_session: Session
) -> None:
    first = office.issue(office.ali, language="fa")
    second = office.issue(office.ali, language="fa")

    assert first.status_code == 201, first.text
    cert = first.json()
    assert (cert["certificate_no"], second.json()["certificate_no"]) == (
        "CRT-1405-00001",
        "CRT-1405-00002",
    )
    assert (cert["kind"], cert["language"], cert["class_name"]) == ("enrollment", "fa", "Grade 7 A")
    body = cert["body"]
    assert "Ali پسر Karim" in body
    assert "سال تعلیمی 1405" in body
    assert "Sayeq High School" in body
    assert "{{" not in body
    log = db_session.scalars(
        select(AuditLog).where(
            AuditLog.entity_type == "student", AuditLog.action == AuditAction.GENERATE
        )
    ).all()
    assert [entry.changes["certificate_no"][1] for entry in log if entry.changes] == [
        "CRT-1405-00001",
        "CRT-1405-00002",
    ]


def test_a_leaving_letter_after_withdrawal(client: TestClient, office: Office) -> None:
    zahra = office.enroll(first_name="Zahra", gender="female")
    enrollment = client.get(
        f"/api/v1/students/{zahra['id']}/enrollments", headers=office.registrar
    ).json()["items"][0]
    client.post(
        f"/api/v1/enrollments/{enrollment['id']}/withdraw",
        headers=office.registrar,
        json={"date": "2026-10-01", "reason": "Moved to Herat"},
    )

    letter = office.issue(zahra, kind="leaving", language="ps").json()

    assert "Zahra" in letter["body"]
    assert "لور" in letter["body"]  # daughter
    assert "۱۴۰۵/۰۷/۰۹" in letter["body"]  # 1 Oct 2026 in Persian digits
    assert "Moved to Herat" in letter["body"]


def test_values_are_inserted_as_plain_text_once(client: TestClient, office: Office) -> None:
    odd = office.enroll(first_name="<b>Odd</b>", father_name="{{date}}")

    body = office.issue(odd).json()["body"]

    assert "<b>Odd</b>" in body
    assert "of {{date}}" in body  # a value is never read again for placeholders


@pytest.mark.parametrize("role", [Role.ACCOUNTANT, Role.TEACHER])
def test_only_student_writers_issue(
    client: TestClient, headers: H, office: Office, role: Role
) -> None:
    response = client.post(
        f"/api/v1/students/{office.ali['id']}/certificates",
        headers=headers[role],
        json={"kind": "enrollment", "language": "en"},
    )

    assert (response.status_code, error_code(response)) == (403, "forbidden")


def test_unknown_students_and_bad_requests(client: TestClient, office: Office) -> None:
    missing = client.post(
        "/api/v1/students/9999/certificates",
        headers=office.registrar,
        json={"kind": "enrollment", "language": "en"},
    )
    bad = office.issue(office.ali, kind="diploma", language="de")

    assert (missing.status_code, error_code(missing)) == (404, "not_found")
    assert {f for f, _ in field_codes(bad)} == {"kind", "language"}
