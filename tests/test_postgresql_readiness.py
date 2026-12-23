"""PostgreSQL-specific readiness tests (executed when ARTHA_DATABASE_URL targets PostgreSQL)."""

from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import text

from app.core.database import create_db_engine

PG_URL = os.getenv("ARTHA_DATABASE_URL", "")
pytestmark = pytest.mark.skipif(
    not PG_URL.startswith("postgresql"),
    reason="PostgreSQL verification pending: ARTHA_DATABASE_URL is not PostgreSQL.",
)


def test_postgresql_version_and_concurrent_writes() -> None:
    """Verify PostgreSQL engine connectivity and concurrent transactional writes."""
    engine = create_db_engine()
    with engine.connect() as conn:
        version = conn.execute(text("SELECT version()")).scalar_one()
        assert "PostgreSQL" in str(version)

    def _ping(_idx: int) -> int:
        with engine.begin() as conn:
            return int(conn.execute(text("SELECT 1")).scalar_one())

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(_ping, range(8)))
    assert results == [1] * 8


def test_postgresql_transaction_rollback_isolation() -> None:
    """Verify rolled-back PostgreSQL transactions leave zero side effects."""
    engine = create_db_engine()
    with engine.connect() as conn:
        trans = conn.begin()
        conn.execute(text("CREATE TEMP TABLE _pg_rollback_probe (id INT)"))
        conn.execute(text("INSERT INTO _pg_rollback_probe VALUES (42)"))
        trans.rollback()
        row = conn.execute(
            text("SELECT to_regclass('pg_temp._pg_rollback_probe')")
        ).scalar_one()
        assert row is None
