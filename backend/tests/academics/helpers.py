from typing import Any

from fastapi.testclient import TestClient

YEARS = "/api/v1/academic-years"

# Jalali 1404 and 1405 as Gregorian ranges (Hamal 1 to the last day of Hoot).
Y1404 = {"name": "1404", "start_date": "2025-03-21", "end_date": "2026-03-20"}
Y1405 = {"name": "1405", "start_date": "2026-03-21", "end_date": "2027-03-20"}
Y1406 = {"name": "1406", "start_date": "2027-03-21", "end_date": "2028-03-19"}


def create_year(client: TestClient, admin: dict[str, str], body: dict[str, str]) -> dict[str, Any]:
    response = client.post(YEARS, headers=admin, json=body)
    assert response.status_code == 201, response.text
    result: dict[str, Any] = response.json()
    return result


def field_codes(response: Any) -> set[tuple[str, str]]:
    return {(f["field"], f["code"]) for f in response.json()["error"]["details"]["fields"]}
