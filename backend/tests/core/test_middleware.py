import json
import logging
import sys

import pytest
from fastapi.testclient import TestClient

from app.core.logging import JsonFormatter


def test_response_carries_generated_request_id(client: TestClient) -> None:
    first = client.get("/api/v1/health").headers["X-Request-ID"]
    second = client.get("/api/v1/health").headers["X-Request-ID"]

    assert first and second and first != second


def test_safe_incoming_request_id_is_reused(client: TestClient) -> None:
    response = client.get("/api/v1/health", headers={"X-Request-ID": "abc-123.x_y"})

    assert response.headers["X-Request-ID"] == "abc-123.x_y"


@pytest.mark.parametrize("bad", ["has space", "x" * 65, "<script>"])
def test_unsafe_incoming_request_id_is_replaced(client: TestClient, bad: str) -> None:
    response = client.get("/api/v1/health", headers={"X-Request-ID": bad})

    assert response.headers["X-Request-ID"] != bad


def test_error_responses_carry_request_id(client: TestClient) -> None:
    assert client.get("/api/v1/nope").headers["X-Request-ID"]


def test_each_request_is_logged_with_structured_fields(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="app.request")

    response = client.get("/api/v1/health?token=should-not-be-logged")

    records = [r for r in caplog.records if r.name == "app.request"]
    assert len(records) == 1
    record = records[0]
    assert record.getMessage() == "request"
    assert record.__dict__["request_id"] == response.headers["X-Request-ID"]
    assert record.__dict__["method"] == "GET"
    assert record.__dict__["path"] == "/api/v1/health"
    assert record.__dict__["status"] == 200
    assert record.__dict__["duration_ms"] >= 0

    line = JsonFormatter().format(record)
    entry = json.loads(line)
    assert entry["event"] == "request"
    assert entry["status"] == 200
    assert "should-not-be-logged" not in line


def test_json_formatter_includes_exception_text() -> None:
    try:
        raise ValueError("boom")
    except ValueError:
        record = logging.LogRecord(
            "app.test", logging.ERROR, __file__, 1, "failed", None, exc_info=sys.exc_info()
        )

    entry = json.loads(JsonFormatter().format(record))

    assert entry["level"] == "ERROR"
    assert "ValueError: boom" in entry["exc_info"]
