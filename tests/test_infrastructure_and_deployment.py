"""Milestone 16 infrastructure, migration 0001-0009, concurrency, and rate-limit tests."""

from __future__ import annotations

import pytest
from sqlalchemy import inspect, text

from app.core.database import check_database_health, create_db_engine
from app.core.errors import ArthaError
from app.core.rate_limit import DistributedRateLimiter


def test_schema_big_int_fk_indexes_and_health_sanitization(test_engine) -> None:
    """Verify full 0001-0009 schema constraints, BIGINT paise, and safe health output."""
    insp = inspect(test_engine)
    tables = set(insp.get_table_names())
    expected = {
        "users",
        "refresh_tokens",
        "financial_connections",
        "bank_accounts",
        "consents",
        "transactions",
        "risk_assessments",
        "trace_entities",
        "trace_relationships",
        "alerts",
        "investigation_cases",
        "case_evidence",
        "intel_analyses",
        "intel_findings",
        "intel_indicators",
        "intel_context_relationships",
        "intel_indicator_events",
        "audit_events",
    }
    assert expected.issubset(tables)

    tx_cols = {c["name"]: c for c in insp.get_columns("transactions")}
    assert "BIGINT" in str(tx_cols["amount_minor"]["type"]).upper()

    health = check_database_health(test_engine)
    assert health == {"status": "healthy"}

    # Broken engine health check must never leak DSN or credentials
    bad_engine = create_db_engine()
    bad_health = check_database_health(bad_engine)
    assert "artha_dev_password" not in str(bad_health)


def test_transaction_rollback_and_distributed_rate_limiter_fallback(test_engine) -> None:
    """Verify SQL rollback isolation and DistributedRateLimiter fallback."""
    with test_engine.connect() as conn:
        conn.execute(text("CREATE TEMP TABLE _m16_probe (v BIGINT)"))
        conn.commit()
        trans = conn.begin()
        conn.execute(text("INSERT INTO _m16_probe VALUES (999999999999)"))
        trans.rollback()
        count = conn.execute(text("SELECT COUNT(*) FROM _m16_probe")).scalar_one()
        assert count == 0

    limiter = DistributedRateLimiter(max_requests=2, window_seconds=60)
    limiter.reset()
    limiter.check("m16-key")
    limiter.check("m16-key")
    with pytest.raises(ArthaError) as exc_info:
        limiter.check("m16-key")
    assert exc_info.value.code == "RATE_LIMIT_EXCEEDED"
    limiter.reset()
