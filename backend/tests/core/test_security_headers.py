"""Security headers on every API response (P9-02, NFR-SEC-4)."""

from pathlib import Path

from fastapi.testclient import TestClient

from app.core.middleware import API_CSP
from app.main import create_app
from tests.conftest import make_settings, sqlite_url


def test_api_responses_carry_the_security_headers(client: TestClient) -> None:
    for response in (
        client.get("/api/v1/health"),
        client.get("/api/v1/students"),  # 401 from the error handler
        client.get("/api/v1/no-such-route"),
    ):
        assert response.headers["Content-Security-Policy"] == API_CSP
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["X-Frame-Options"] == "DENY"
        assert response.headers["Referrer-Policy"] == "no-referrer"
        assert "Strict-Transport-Security" not in response.headers


def test_the_docs_page_gets_a_policy_that_lets_it_load(client: TestClient) -> None:
    response = client.get("/api/docs")

    assert response.status_code == 200
    assert "cdn.jsdelivr.net" in response.headers["Content-Security-Policy"]
    assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]


def test_production_adds_hsts_and_has_no_docs(tmp_path: Path) -> None:
    app = create_app(
        make_settings(
            ENV="production",
            SECRET_KEY="k3Vq9-zP0xLw7RtYb2NcJ8mHs4UeD6aF",
            DATABASE_URL=sqlite_url(tmp_path / "x.db"),
        )
    )
    with TestClient(app) as client:
        health = client.get("/api/v1/health")
        docs = client.get("/api/docs")
        schema = client.get("/api/openapi.json")

    assert health.headers["Strict-Transport-Security"] == "max-age=31536000; includeSubDomains"
    assert (docs.status_code, schema.status_code) == (404, 404)


def test_cors_allows_only_the_configured_origins(tmp_path: Path) -> None:
    app = create_app(
        make_settings(CORS_ORIGINS="https://school.lan", DATABASE_URL=sqlite_url(tmp_path / "x.db"))
    )
    preflight = {"Access-Control-Request-Method": "POST"}
    with TestClient(app) as client:
        allowed = client.options(
            "/api/v1/auth/login", headers={"Origin": "https://school.lan", **preflight}
        )
        other = client.options(
            "/api/v1/auth/login", headers={"Origin": "https://evil.example", **preflight}
        )

    assert allowed.headers["Access-Control-Allow-Origin"] == "https://school.lan"
    assert allowed.headers["Access-Control-Allow-Credentials"] == "true"
    assert "Access-Control-Allow-Origin" not in other.headers
