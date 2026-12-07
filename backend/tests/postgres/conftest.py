"""Tests that need PostgreSQL itself (P9-01). They run when `TEST_DATABASE_URL` points at
PostgreSQL (the CI matrix does) and are skipped on SQLite."""

import pytest


@pytest.fixture(autouse=True)
def _postgres_only(database_url: str) -> None:
    if database_url.startswith("sqlite"):
        pytest.skip("needs PostgreSQL (set TEST_DATABASE_URL)")
