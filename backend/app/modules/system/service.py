from importlib.metadata import version

from app.core.config import Settings
from app.modules.system.schemas import HealthRead

PACKAGE_NAME = "sayeq-backend"


def app_version() -> str:
    """The backend version, read from the installed package metadata (pyproject.toml)."""
    return version(PACKAGE_NAME)


def get_health(settings: Settings) -> HealthRead:
    return HealthRead(status="ok", version=app_version(), env=settings.ENV)
