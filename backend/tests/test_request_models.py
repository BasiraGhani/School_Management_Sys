"""Mass-assignment guard (P9-02, docs/SECURITY_REVIEW.md): every JSON request body refuses
fields it does not declare, so a caller cannot set what the endpoint does not offer (an id,
a status, `created_by`, a total)."""

from fastapi.routing import iter_route_contexts
from pydantic import BaseModel

from app.main import create_app
from tests.conftest import make_settings


def models_in(annotation: object, found: list[type[BaseModel]]) -> list[type[BaseModel]]:
    """Every model in `annotation`, through fields, lists and unions."""
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        if annotation in found:
            return found
        found.append(annotation)
        for field in annotation.model_fields.values():
            models_in(field.annotation, found)
    for argument in getattr(annotation, "__args__", ()):
        models_in(argument, found)
    return found


def body_models() -> dict[str, list[type[BaseModel]]]:
    """'METHOD /path' → the models its JSON body is made of."""
    app = create_app(make_settings())
    bodies: dict[str, list[type[BaseModel]]] = {}
    for context in iter_route_contexts(app.routes):
        dependant = getattr(context.route, "dependant", None)
        if dependant is None:
            continue
        for param in dependant.body_params:
            models = models_in(param.field_info.annotation, [])
            for method in sorted(context.methods or []):
                bodies.setdefault(f"{method} {context.path}", []).extend(models)
    return bodies


def test_routes_with_bodies_were_found() -> None:
    bodies = body_models()

    assert len(bodies) > 50
    # A body that is a list of models is walked too.
    assert [m.__name__ for m in bodies["PUT /api/v1/mark-sheets/{sheet_id}/marks"]] == ["MarkIn"]


def test_every_request_body_refuses_unknown_fields() -> None:
    lax = sorted(
        f"{route}: {model.__name__}"
        for route, models in body_models().items()
        for model in models
        if model.model_config.get("extra") != "forbid"
    )

    assert lax == []
