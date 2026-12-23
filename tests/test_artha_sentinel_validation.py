"""Validation tests for ARTHA SENTINEL: feature isolation, scoring bounds, and ML governance."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from intelligence.anomaly import (
    build_synthetic_training_vectors,
    score_with_isolation_forest,
    train_baseline_isolation_forest,
)
from intelligence.features import TxnRecord, compute_transaction_features
from intelligence.rules import RuleFinding, evaluate_deterministic_rules
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import MLModelVersion, Transaction, User
from app.modules.artha_sentinel.service import _aggregate_rule_score


def _txn(
    *,
    amount_minor: int,
    direction: str = "debit",
    counterparty: str | None = "cp@upi",
    occurred_at: datetime | None = None,
) -> TxnRecord:
    return TxnRecord(
        id=uuid.uuid4(),
        amount_minor=amount_minor,
        direction=direction,
        transaction_type="UPI",
        counterparty=counterparty,
        occurred_at=occurred_at or datetime(2026, 12, 23, 10, 0, tzinfo=UTC),
    )


def test_target_exclusion_equal_timestamp_and_missing_counterparty() -> None:
    ts = datetime(2026, 12, 23, 10, 0, tzinfo=UTC)
    target = _txn(amount_minor=500_000, counterparty=None, occurred_at=ts)
    equal_ts_peer = _txn(amount_minor=100_000, counterparty="peer@upi", occurred_at=ts)

    # Target passed inside account_history must be excluded from its own baseline
    fv = compute_transaction_features(target, [target, equal_ts_peer])
    assert fv.history_sample_count == 1
    assert fv.median_amount_minor == 100_000
    assert fv.tx_count_15m == 2
    assert fv.new_counterparty_flag is False
    assert any("missing counterparty" in n for n in fv.data_quality_notes)


def test_rule_boundaries_and_configurable_thresholds() -> None:
    ts = datetime(2026, 12, 23, 10, 0, tzinfo=UTC)
    # Just below default VAL-001 (5,000,000 paise)
    below = _txn(amount_minor=4_999_999, occurred_at=ts)
    fv_below = compute_transaction_features(below, [])
    assert "VAL-001" not in {f.rule_id for f in evaluate_deterministic_rules(below, fv_below)}

    # Override threshold to 4,000,000 without touching source code
    overridden = evaluate_deterministic_rules(
        below, fv_below, thresholds_override={"VAL-001": {"min_amount_minor": 4_000_000}}
    )
    assert "VAL-001" in {f.rule_id for f in overridden}


def test_score_aggregation_correlation_dampening_and_zero_findings() -> None:
    assert _aggregate_rule_score([]) == Decimal("0.00")

    f1 = RuleFinding(
        rule_id="VEL-001",
        rule_version="1.0",
        category="velocity",
        severity="high",
        score_contribution=Decimal("22.00"),
        title="t1",
        rationale="r1",
        details={},
        evidence_refs=[],
    )
    f2 = RuleFinding(
        rule_id="VEL-002",
        rule_version="1.0",
        category="velocity",
        severity="medium",
        score_contribution=Decimal("12.00"),
        title="t2",
        rationale="r2",
        details={},
        evidence_refs=[],
    )
    assert _aggregate_rule_score([f1]) == Decimal("22.00")
    # Correlated second rule in same category is dampened by 0.5x: 22 + 0.5*12 = 28.00
    assert _aggregate_rule_score([f1, f2]) == Decimal("28.00")


def test_anomaly_schema_mismatch_and_non_finite_rejection() -> None:
    with pytest.raises(ValueError):
        train_baseline_isolation_forest([[float("nan")] * 10] * 25)

    vectors = build_synthetic_training_vectors(seed=42, count=40)
    artifact = train_baseline_isolation_forest(vectors, random_seed=42)

    txn = _txn(amount_minor=100_000)
    fv = compute_transaction_features(txn, [])
    bad_fv = TxnRecord  # dummy ref unused
    assert bad_fv is not None
    # Simulate schema mismatch
    fv_mismatch = type(fv)(**{**fv.__dict__, "feature_version": "feat-9.9.9"})
    with pytest.raises(ValueError, match="Feature schema version mismatch"):
        score_with_isolation_forest(artifact.artifact_bytes, artifact.artifact_sha256, fv_mismatch)


def _reg_login(client: TestClient, email: str) -> dict[str, str]:
    client.post("/v1/auth/register", json={"email": email, "password": "StrongPassword!123"})
    tok = client.post(
        "/v1/auth/login", json={"identifier": email, "password": "StrongPassword!123"}
    ).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def test_cross_account_isolation_untrusted_path_rollback_and_version_preservation(
    client: TestClient, test_engine
) -> None:
    headers_u = _reg_login(client, "val_u@example.test")
    headers_an = _reg_login(client, "val_an@example.test")

    with Session(test_engine) as session:
        an = session.scalar(select(User).where(User.email == "val_an@example.test"))
        assert an is not None
        an.role = "analyst"
        session.commit()

    # Two separate connections/accounts for the same user
    c1 = client.post("/v1/connections", headers=headers_u, json={"provider_id": "demo_synthetic"}).json()
    c2 = client.post("/v1/connections", headers=headers_u, json={"provider_id": "demo_synthetic"}).json()
    con1 = client.post(
        "/v1/consents",
        headers=headers_u,
        json={
            "provider_id": "demo_synthetic",
            "connection_id": c1["id"],
            "purpose": "Test",
            "scope": {"transactions": "ingest"},
        },
    ).json()
    con2 = client.post(
        "/v1/consents",
        headers=headers_u,
        json={
            "provider_id": "demo_synthetic",
            "connection_id": c2["id"],
            "purpose": "Test",
            "scope": {"transactions": "ingest"},
        },
    ).json()

    client.post(
        "/v1/transactions/synthetic",
        headers=headers_u,
        json={"connection_id": c1["id"], "consent_id": con1["id"], "count": 10, "seed": 11},
    )
    client.post(
        "/v1/transactions/synthetic",
        headers=headers_u,
        json={"connection_id": c2["id"], "consent_id": con2["id"], "count": 10, "seed": 22},
    )

    txns = client.get("/v1/transactions", headers=headers_u).json()["items"]
    txn_c1 = txns[0]

    # Assess without ML model registered -> deterministic_rules only
    a1 = client.post(
        "/v1/risk/assess", headers=headers_u, json={"transaction_id": txn_c1["id"]}
    ).json()
    assert a1["detection_method"] == "deterministic_rules"
    assert a1["model_version"] == "none"

    # Evidence refs must all belong to txn_c1's account
    with Session(test_engine) as session:
        c1_acct_id = uuid.UUID(txn_c1["account_id"])
        for ref in a1["evidence_refs"]:
            ev_txn = session.get(Transaction, uuid.UUID(ref["transaction_id"]))
            assert ev_txn is not None
            assert ev_txn.account_id == c1_acct_id

    # Train v0.1.0 and v0.2.0; duplicate version rejected (409)
    assert (
        client.post(
            "/v1/risk/models/train-baseline",
            headers=headers_an,
            json={"model_version": "iforest-val-0.1", "random_seed": 42, "sample_count": 40},
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/v1/risk/models/train-baseline",
            headers=headers_an,
            json={"model_version": "iforest-val-0.1", "random_seed": 42, "sample_count": 40},
        ).status_code
        == 409
    )
    assert (
        client.post(
            "/v1/risk/models/train-baseline",
            headers=headers_an,
            json={"model_version": "iforest-val-0.2", "random_seed": 43, "sample_count": 40},
        ).status_code
        == 201
    )

    # Customer cannot activate/rollback models (403); analyst can roll back to v0.1
    assert (
        client.post("/v1/risk/models/iforest-val-0.1/activate", headers=headers_u).status_code == 403
    )
    rb = client.post("/v1/risk/models/iforest-val-0.1/activate", headers=headers_an)
    assert rb.status_code == 200
    assert rb.json()["status"] == "active"

    # Historical assessment a1 preserves its original model_version ("none")
    a1_after = client.get(f"/v1/risk/assessments/{a1['id']}", headers=headers_u).json()
    assert a1_after["model_version"] == "none"

    # Untrusted artifact path in DB is rejected safely without crashing
    with Session(test_engine) as session:
        m = session.scalar(
            select(MLModelVersion).where(MLModelVersion.model_version == "iforest-val-0.1")
        )
        assert m is not None
        m.artifact_path = "C:/Windows/System32/untrusted.pkl"
        session.commit()

    a2 = client.post(
        "/v1/risk/assess", headers=headers_u, json={"transaction_id": txn_c1["id"]}
    ).json()
    assert a2["detection_method"] == "deterministic_rules"
    assert any("outside trusted storage" in lim for lim in a2["limitations"])
