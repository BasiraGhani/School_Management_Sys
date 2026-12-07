from importlib.metadata import version

from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import make_settings


def test_health_returns_status_version_and_env(client: TestClient) -> None:
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "version": version("sayeq-backend"),
        "env": "test",
    }


def test_health_is_only_under_api_prefix(client: TestClient) -> None:
    assert client.get("/health").status_code == 404


def test_docs_available_outside_production(client: TestClient) -> None:
    assert client.get("/api/docs").status_code == 200
    assert client.get("/api/openapi.json").status_code == 200


def test_docs_disabled_in_production() -> None:
    app = create_app(
        make_settings(ENV="production", SECRET_KEY="a-strong-production-secret-for-the-test")
    )
    with TestClient(app) as client:
        assert client.get("/api/docs").status_code == 404
        assert client.get("/api/openapi.json").status_code == 404
        assert client.get("/api/v1/health").json()["env"] == "production"
