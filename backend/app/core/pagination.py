"""Paginated lists (ARCHITECTURE.md §3).

Usage in a router:

    @router.get("/things", response_model=Page[ThingRead])
    def list_things(db: DbSession, params: Pagination) -> Page[ThingRead]:
        stmt = select(Thing).order_by(Thing.name, Thing.id)
        return paginate(db, stmt, params).map(ThingRead.model_validate)
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import Depends, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import ColumnElement, Select, func, select
from sqlalchemy.orm import QueryableAttribute, Session

from app.core.errors import ValidationFailed

DEFAULT_PAGE_SIZE = 25
MAX_PAGE_SIZE = 100


class Page[T](BaseModel):
    """`{ "items": [...], "total": 0, "page": 1, "page_size": 25 }`"""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    items: list[T]
    total: int
    page: int
    page_size: int

    def map[U](self, fn: Callable[[T], U]) -> "Page[U]":
        """The same page with every item converted, e.g. ORM rows to read schemas."""
        return Page[U](
            items=[fn(item) for item in self.items],
            total=self.total,
            page=self.page,
            page_size=self.page_size,
        )


@dataclass(frozen=True)
class PageParams:
    page: int = 1
    page_size: int = DEFAULT_PAGE_SIZE

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


def page_params(
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
) -> PageParams:
    return PageParams(page=page, page_size=page_size)


Pagination = Annotated[PageParams, Depends(page_params)]


def paginate[M](db: Session, stmt: Select[M], params: PageParams) -> Page[M]:
    """Run `stmt` for one page and count the full result.

    `stmt` must already be ordered, ending with a unique column (normally `id`), so that
    pages are deterministic.
    """
    if not stmt._order_by_clauses:
        raise ValueError("paginate() needs an ordered statement (add .order_by(..., Model.id))")
    count_stmt = select(func.count()).select_from(stmt.order_by(None).subquery())
    total = db.scalar(count_stmt) or 0
    items = list(db.scalars(stmt.limit(params.page_size).offset(params.offset)))
    return Page[M](items=items, total=total, page=params.page, page_size=params.page_size)


def sort_order(
    sort: str | None,
    allowed: Mapping[str, ColumnElement[Any] | QueryableAttribute[Any]],
    default: str,
) -> list[ColumnElement[Any]]:
    """ORDER BY clauses for `sort` ("field" ascending, "-field" descending).

    `allowed` maps public field names to columns; anything else is a 422 on `sort`. The caller
    appends the primary key so the order is deterministic (ARCHITECTURE.md §3).
    """
    requested = sort or default
    descending = requested.startswith("-")
    column = allowed.get(requested.removeprefix("-"))
    if column is None:
        raise ValidationFailed([{"field": "sort", "code": "invalid_choice"}])
    return [column.desc() if descending else column.asc()]


SortParam = Annotated[
    str | None,
    Query(description="Field to sort by; prefix with '-' for descending.", max_length=50),
]
