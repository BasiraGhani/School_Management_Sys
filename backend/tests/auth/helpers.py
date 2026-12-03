from fastapi.testclient import TestClient
from httpx2 import Response

from tests.factories import DEFAULT_PASSWORD

LOGIN = "/api/v1/auth/login"
REFRESH = "/api/v1/auth/refresh"
LOGOUT = "/api/v1/auth/logout"
ME = "/api/v1/auth/me"
CHANGE_PASSWORD = "/api/v1/auth/change-password"


def login(client: TestClient, username: str, password: str = DEFAULT_PASSWORD) -> Response:
    return client.post(LOGIN, json={"username": username, "password": password})


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def refresh_cookie_header(response: Response) -> str:
    """The Set-Cookie header for the refresh token in `response`."""
    headers = [h for h in response.headers.get_list("set-cookie") if h.startswith("refresh_token=")]
    assert len(headers) == 1, headers
    return headers[0]


def refresh_token_of(response: Response) -> str:
    return refresh_cookie_header(response).split(";", 1)[0].split("=", 1)[1]


def use_refresh_token(client: TestClient, token: str | None) -> None:
    """Make the client present exactly this refresh token (or none) on the next request."""
    client.cookies.clear()
    if token is not None:
        client.cookies.set("refresh_token", token)


def error_code(response: Response) -> str:
    code: str = response.json()["error"]["code"]
    return code
