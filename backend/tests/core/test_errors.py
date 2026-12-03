from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field

from app.core.errors import (
    AppError,
    Conflict,
    Forbidden,
    NotAuthenticated,
    NotFound,
    ValidationFailed,
)


class Payload(BaseModel):
    name: str = Field(min_length=2)
    age: int


@pytest.fixture
def app(app: FastAPI) -> FastAPI:
    """The real app plus throwaway routes that raise each kind of error."""

    @app.get("/test/boom")
    def boom() -> None:
        raise RuntimeError("secret internal detail")

    @app.post("/test/body")
    def body(payload: Payload) -> Payload:
        return payload

    errors: dict[str, AppError] = {
        "not_authenticated": NotAuthenticated(),
        "forbidden": Forbidden(),
        "not_found": NotFound(),
        "conflict": Conflict("Section is at capacity.", code="section_full"),
        "validation": ValidationFailed([{"field": "phone", "code": "too_short"}]),
    }

    @app.get("/test/raise/{kind}")
    def raise_error(kind: str) -> None:
        raise errors[kind]

    return app


def assert_envelope(body: dict[str, Any], code: str) -> dict[str, Any]:
    assert set(body) == {"error"}
    error: dict[str, Any] = body["error"]
    assert set(error) == {"code", "message", "details"}
    assert error["code"] == code
    assert isinstance(error["message"], str) and error["message"]
    return error


def test_unknown_route_returns_404_envelope(client: TestClient) -> None:
    response = client.get("/api/v1/does-not-exist")

    assert response.status_code == 404
    assert_envelope(response.json(), "not_found")


def test_wrong_method_returns_405_envelope(client: TestClient) -> None:
    response = client.post("/api/v1/health")

    assert response.status_code == 405
    assert_envelope(response.json(), "method_not_allowed")


def test_unhandled_exception_returns_500_envelope_without_details(client: TestClient) -> None:
    response = client.get("/test/boom")

    assert response.status_code == 500
    error = assert_envelope(response.json(), "internal_error")
    assert error["details"] == {}
    assert "Traceback" not in response.text
    assert "secret internal detail" not in response.text
    assert "RuntimeError" not in response.text
    assert response.headers.get("X-Request-ID")


def test_invalid_body_returns_422_envelope_with_field_errors(client: TestClient) -> None:
    response = client.post("/test/body", json={"name": "a"})

    assert response.status_code == 422
    error = assert_envelope(response.json(), "validation_error")
    fields = {(f["field"], f["code"]) for f in error["details"]["fields"]}
    assert fields == {("name", "string_too_short"), ("age", "missing")}


def test_malformed_json_returns_422_envelope(client: TestClient) -> None:
    response = client.post(
        "/test/body", content=b"{not json", headers={"Content-Type": "application/json"}
    )

    assert response.status_code == 422
    assert_envelope(response.json(), "validation_error")


@pytest.mark.parametrize(
    ("kind", "status", "code"),
    [
        ("not_authenticated", 401, "not_authenticated"),
        ("forbidden", 403, "forbidden"),
        ("not_found", 404, "not_found"),
        ("conflict", 409, "section_full"),
        ("validation", 422, "validation_error"),
    ],
)
def test_app_errors_render_as_envelope(
    client: TestClient, kind: str, status: int, code: str
) -> None:
    response = client.get(f"/test/raise/{kind}")

    assert response.status_code == status
    assert_envelope(response.json(), code)


def test_conflict_keeps_custom_message_and_validation_keeps_fields(client: TestClient) -> None:
    conflict = client.get("/test/raise/conflict").json()["error"]
    assert conflict["message"] == "Section is at capacity."

    validation = client.get("/test/raise/validation").json()["error"]
    assert validation["details"] == {"fields": [{"field": "phone", "code": "too_short"}]}
