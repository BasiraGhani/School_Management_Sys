import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.permissions import Role
from tests.auth.helpers import bearer, login
from tests.factories import make_user


@pytest.fixture
def headers(client: TestClient, db_session: Session) -> dict[Role, dict[str, str]]:
    """Signed-in headers for one user per role."""
    result = {}
    for role in Role:
        make_user(db_session, username=f"as-{role.value}", roles=[role])
        result[role] = bearer(login(client, f"as-{role.value}").json()["access_token"])
    return result
