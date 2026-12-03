"""Guard test (ARCHITECTURE.md §4.4): every route needs authentication unless allow-listed.

Routes are walked with FastAPI's public `iter_route_contexts`, which descends into included
routers (FastAPI 0.165 keeps them nested in `app.routes`) and gives each route its full path,
methods and effective dependencies, including router-level ones.
"""

from fastapi import APIRouter, Depends, FastAPI
from fastapi.dependencies.models import Dependant
from fastapi.routing import iter_route_contexts

from app.core.permissions import Permission, require
from app.main import create_app
from app.modules.auth.dependencies import get_authenticated_user
from tests.conftest import make_settings

# ARCHITECTURE.md §4.4. "*" means every method.
PUBLIC_ROUTES = {
    ("GET", "/api/v1/health"),
    ("POST", "/api/v1/auth/login"),
    ("POST", "/api/v1/auth/refresh"),
    ("*", "/api/v1/settings/public"),
    ("GET", "/api/v1/settings/logo"),
}
# Interactive docs; these routes do not exist in production (ENV=production disables them).
DOCS_PATHS = {"/api/openapi.json", "/api/docs", "/docs/oauth2-redirect"}


def requires_authentication(dependant: Dependant) -> bool:
    return any(
        sub.call is get_authenticated_user or requires_authentication(sub)
        for sub in dependant.dependencies
    )


def unauthenticated_routes(app: FastAPI) -> list[str]:
    """'METHOD /path' for every route that is neither public nor authenticated."""
    offenders: list[str] = []
    for route in iter_route_contexts(app.routes):
        if route.path in DOCS_PATHS:
            continue
        for method in sorted(route.methods or {"*"}):
            if (method, route.path) in PUBLIC_ROUTES or ("*", route.path) in PUBLIC_ROUTES:
                continue
            if route.dependant is None or not requires_authentication(route.dependant):
                offenders.append(f"{method} {route.path}")
    return offenders


def all_routes(app: FastAPI) -> set[str]:
    return {
        f"{method} {route.path}"
        for route in iter_route_contexts(app.routes)
        for method in route.methods or {"*"}
    }


def fresh_app() -> FastAPI:
    return create_app(make_settings())


def test_every_route_of_the_app_is_public_or_authenticated() -> None:
    assert unauthenticated_routes(fresh_app()) == []


def test_the_walk_reaches_routes_inside_included_routers() -> None:
    routes = all_routes(fresh_app())

    assert {"GET /api/v1/health", "POST /api/v1/auth/login", "PATCH /api/v1/auth/me"} <= routes


def test_a_new_unauthenticated_route_is_caught() -> None:
    app = fresh_app()

    @app.get("/api/v1/leaky")
    def leaky() -> dict[str, str]:
        return {"secret": "data"}

    assert unauthenticated_routes(app) == ["GET /api/v1/leaky"]


def test_a_route_hidden_in_nested_routers_is_caught() -> None:
    app = fresh_app()
    outer = APIRouter(prefix="/outer")
    inner = APIRouter(prefix="/inner")

    @inner.post("/leaky")
    def leaky() -> None:
        return None

    outer.include_router(inner)
    app.include_router(outer, prefix="/api/v1")

    assert unauthenticated_routes(app) == ["POST /api/v1/outer/inner/leaky"]


def test_router_level_require_counts_as_authentication() -> None:
    app = fresh_app()
    protected = APIRouter(
        prefix="/api/v1/protected", dependencies=[Depends(require(Permission.USERS_MANAGE))]
    )

    @protected.get("/thing")
    def thing() -> None:
        return None

    app.include_router(protected)

    assert unauthenticated_routes(app) == []
    assert "GET /api/v1/protected/thing" in all_routes(app)


def test_the_allowlist_is_per_method() -> None:
    app = fresh_app()

    @app.delete("/api/v1/auth/login")
    def not_allowed() -> None:
        return None

    assert unauthenticated_routes(app) == ["DELETE /api/v1/auth/login"]
