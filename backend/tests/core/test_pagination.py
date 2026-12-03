import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import DbSession
from app.core.pagination import Page, PageParams, Pagination, paginate
from app.core.sequences import SequenceCounter


class CounterRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    key: str
    next_value: int


@pytest.fixture
def counters(db_session: Session) -> None:
    db_session.add_all(SequenceCounter(key=f"k{n:02d}", next_value=n) for n in range(30))
    db_session.flush()


@pytest.mark.usefixtures("counters")
def test_paginate_returns_requested_page_and_total(db_session: Session) -> None:
    stmt = select(SequenceCounter).order_by(SequenceCounter.key, SequenceCounter.id)

    page = paginate(db_session, stmt, PageParams(page=2, page_size=10))

    assert page.total == 30
    assert (page.page, page.page_size) == (2, 10)
    assert [c.key for c in page.items] == [f"k{n:02d}" for n in range(10, 20)]


@pytest.mark.usefixtures("counters")
def test_page_past_the_end_is_empty_with_total(db_session: Session) -> None:
    stmt = select(SequenceCounter).order_by(SequenceCounter.key, SequenceCounter.id)

    page = paginate(db_session, stmt, PageParams(page=5, page_size=10))

    assert page.items == []
    assert page.total == 30


@pytest.mark.usefixtures("counters")
def test_filtered_statement_counts_only_matching_rows(db_session: Session) -> None:
    stmt = (
        select(SequenceCounter)
        .where(SequenceCounter.key.like("k1%"))
        .order_by(SequenceCounter.key, SequenceCounter.id)
    )

    page = paginate(db_session, stmt, PageParams(page=1, page_size=5))

    assert page.total == 10
    assert len(page.items) == 5


def test_unordered_statement_is_refused(db_session: Session) -> None:
    with pytest.raises(ValueError, match="ordered"):
        paginate(db_session, select(SequenceCounter), PageParams())


@pytest.mark.usefixtures("counters")
def test_map_converts_items_and_keeps_counts(db_session: Session) -> None:
    stmt = select(SequenceCounter).order_by(SequenceCounter.key, SequenceCounter.id)

    page = paginate(db_session, stmt, PageParams(page=1, page_size=2)).map(
        CounterRead.model_validate
    )

    assert page.items == [
        CounterRead(key="k00", next_value=0),
        CounterRead(key="k01", next_value=1),
    ]
    assert (page.total, page.page, page.page_size) == (30, 1, 2)


# --- through the API ----------------------------------------------------------------------


@pytest.fixture
def app(app: FastAPI) -> FastAPI:
    @app.get("/test/counters", response_model=Page[CounterRead])
    def list_counters(db: DbSession, params: Pagination) -> Page[CounterRead]:
        stmt = select(SequenceCounter).order_by(SequenceCounter.key, SequenceCounter.id)
        return paginate(db, stmt, params).map(CounterRead.model_validate)

    return app


@pytest.mark.usefixtures("counters")
def test_list_endpoint_defaults_and_envelope_shape(client: TestClient) -> None:
    body = client.get("/test/counters").json()

    assert set(body) == {"items", "total", "page", "page_size"}
    assert (body["total"], body["page"], body["page_size"]) == (30, 1, 25)
    assert len(body["items"]) == 25
    assert body["items"][0] == {"key": "k00", "next_value": 0}


@pytest.mark.usefixtures("counters")
def test_list_endpoint_honours_page_and_page_size(client: TestClient) -> None:
    body = client.get("/test/counters", params={"page": 3, "page_size": 12}).json()

    assert [item["key"] for item in body["items"]] == [f"k{n:02d}" for n in range(24, 30)]


@pytest.mark.parametrize(
    "params",
    [{"page": 0}, {"page": -1}, {"page_size": 0}, {"page_size": 101}, {"page": "x"}],
)
def test_invalid_paging_parameters_are_rejected(
    client: TestClient, params: dict[str, object]
) -> None:
    response = client.get("/test/counters", params=params)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
