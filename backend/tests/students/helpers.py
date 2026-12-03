from typing import Any

from fastapi.testclient import TestClient

STUDENTS = "/api/v1/students"
GUARDIANS = "/api/v1/guardians"


def student_body(**overrides: Any) -> dict[str, Any]:
    return {
        "first_name": "احمد",
        "father_name": "محمود",
        "gender": "male",
        "admission_date": "2026-03-21",
        **overrides,
    }


def guardian_body(**overrides: Any) -> dict[str, Any]:
    return {"full_name": "محمود کریمی", "phone": "0700 111 222", **overrides}


def admit(client: TestClient, headers: dict[str, str], **overrides: Any) -> dict[str, Any]:
    response = client.post(STUDENTS, headers=headers, json=student_body(**overrides))
    assert response.status_code == 201, response.text
    result: dict[str, Any] = response.json()
    return result
