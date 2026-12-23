"""Comprehensive tests for ARTHA SENTINEL: features, rules, Isolation Forest, APIs, and security."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from intelligence.anomaly import (
    build_synthetic_training_vectors,
    score_with_isolation_forest,
    train_baseline_isolation_forest,
)
from intelligence.features import TxnRecord, compute_transaction_features
from intelligence.rules import evaluate_deterministic_rules
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditEvent, User


def _txn(
    *,
    amount_minor: int,
    direction: str = "debit",
    counterparty: str | None = "merchant_a@okaxis",
    occurred_at: datetime | None = None,
    txn_type: str = "UPI",
) -> TxnRecord:
    return TxnRecord(
        id=uuid.uuid4(),
        amount_minor=amount_minor,
        direction=direction,
        transaction_type=txn_type,
        counterparty=counterparty,
        occurred_at=occurred_at or datetime(2026, 12, 23, 10, 0, tzinfo=UTC),
    )


def test_feature_engineering_no_future_leakage_and_insufficient_history() -> None:
    base = datetime(2026, 12, 23, 10, 0, tzinfo=UTC)
    prior_1 = _txn(amount_minor=20_000, counterparty="cp1@upi", occurred_at=base - timedelta(hours=2))
    prior_2 = _txn(amount_minor=40_000, counterparty="cp2@upi", occurred_at=base - timedelta(hours=1))
    target = _txn(amount_minor=100_000, counterparty="cp3@upi", occurred_at=base)
    # Future transaction must NEVER leak into target's features
    future_txn = _txn(
        amount_minor=99_000_000,
        counterparty="cp3@upi",
        occurred_at=base + timedelta(minutes=5),
    )

    fv = compute_transaction_features(target, [prior_1, prior_2, target, future_txn])
    assert fv.has_sufficient_history is False
    assert fv.history_sample_count == 2
    assert fv.median_amount_minor == 30_000
    assert fv.avg_amount_minor == 30_000
    assert fv.new_counterparty_flag is True  # future_txn's cp3@upi did not leak!
    assert fv.tx_count_15m == 1
    assert any("Limited account history" in n for n in fv.data_quality_notes)


def test_all_deterministic_rules_and_boundaries() -> None:
    # 03:30 IST == 22:00 UTC previous day (unusual late-night IST hour)
    night_utc = datetime(2026, 12, 22, 22, 0, tzinfo=UTC)
    history = [
        _txn(amount_minor=100_000, counterparty="regular@upi", occurred_at=night_utc - timedelta(days=3)),
        _txn(amount_minor=100_000, counterparty="regular@upi", occurred_at=night_utc - timedelta(days=2)),
        _txn(amount_minor=100_000, counterparty="regular@upi", occurred_at=night_utc - timedelta(days=1)),
        _txn(amount_minor=100_000, counterparty="regular@upi", occurred_at=night_utc - timedelta(hours=12)),
        _txn(amount_minor=100_000, counterparty="regular@upi", occurred_at=night_utc - timedelta(hours=6)),
        # Recent inflow within 30m + rapid burst within 15m + repeat new counterparty within 24h
        _txn(
            amount_minor=6_000_000,
            direction="credit",
            counterparty="inflow_src@upi",
            occurred_at=night_utc - timedelta(minutes=20),
        ),
        _txn(
            amount_minor=500_000,
            direction="debit",
            counterparty="new_mule@upi",
            occurred_at=night_utc - timedelta(minutes=10),
        ),
        _txn(
            amount_minor=500_000,
            direction="debit",
            counterparty="regular@upi",
            occurred_at=night_utc - timedelta(minutes=8),
        ),
        _txn(
            amount_minor=500_000,
            direction="debit",
            counterparty="regular@upi",
            occurred_at=night_utc - timedelta(minutes=5),
        ),
    ]
    target = _txn(
        amount_minor=5_500_000,  # ₹55,000 -> VAL-001, VAL-002, FM-001, TIME-001, CP-002, VEL-001, VEL-002
        direction="debit",
        counterparty="new_mule@upi",
        occurred_at=night_utc,
    )

    fv = compute_transaction_features(target, history)
    findings = evaluate_deterministic_rules(target, fv)
    rule_ids = {f.rule_id for f in findings}

    assert {"VEL-001", "VEL-002", "VAL-001", "VAL-002", "CP-002", "FM-001", "FM-002", "TIME-001"}.issubset(
        rule_ids
    )
    # Check CP-001 triggers on first-seen high debit
    cp1_target = _txn(amount_minor=1_000_000, direction="debit", counterparty="brand_new@upi", occurred_at=night_utc)
    cp1_fv = compute_transaction_features(cp1_target, history)
    assert "CP-001" in {f.rule_id for f in evaluate_deterministic_rules(cp1_target, cp1_fv)}


def test_isolation_forest_training_inference_and_integrity() -> None:
    with pytest.raises(ValueError):
        train_baseline_isolation_forest([[1.0] * 10] * 5)

    vectors = build_synthetic_training_vectors(seed=42, count=80)
    artifact = train_baseline_isolation_forest(vectors, random_seed=42)
    assert artifact.training_sample_count == 80

    normal_txn = _txn(amount_minor=50_000)
    normal_fv = compute_transaction_features(normal_txn, [])
    score, ver = score_with_isolation_forest(
        artifact.artifact_bytes, artifact.artifact_sha256, normal_fv
    )
    assert Decimal("0.00") <= score <= Decimal("100.00")
    assert ver == artifact.model_version

    # Tampered SHA-256 must fail integrity verification
    with pytest.raises(ValueError):
        score_with_isolation_forest(artifact.artifact_bytes, "0" * 64, normal_fv)


def _reg_login(client: TestClient, email: str) -> dict[str, str]:
    client.post("/v1/auth/register", json={"email": email, "password": "StrongPassword!123"})
    tok = client.post(
        "/v1/auth/login", json={"identifier": email, "password": "StrongPassword!123"}
    ).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def test_sentinel_api_hybrid_assessment_rbac_and_isolation(
    client: TestClient, test_engine
) -> None:
    headers_a = _reg_login(client, "sent_a@example.test")
    headers_b = _reg_login(client, "sent_b@example.test")
    headers_analyst = _reg_login(client, "sent_analyst@example.test")

    # Promote analyst role in DB
    with Session(test_engine) as session:
        analyst = session.scalar(select(User).where(User.email == "sent_analyst@example.test"))
        assert analyst is not None
        analyst.role = "analyst"
        session.commit()

    # Customer cannot train ML baseline model
    assert (
        client.post(
            "/v1/risk/models/train-baseline",
            headers=headers_a,
            json={"model_version": "iforest-0.1.0", "random_seed": 42, "sample_count": 60},
        ).status_code
        == 403
    )

    # Analyst trains baseline model
    train_resp = client.post(
        "/v1/risk/models/train-baseline",
        headers=headers_analyst,
        json={"model_version": "iforest-0.1.0", "random_seed": 42, "sample_count": 60},
    )
    assert train_resp.status_code == 201
    assert train_resp.json()["model_version"] == "iforest-0.1.0"

    # User A creates synthetic connection, consent, and generates transactions
    conn = client.post(
        "/v1/connections", headers=headers_a, json={"provider_id": "demo_synthetic"}
    ).json()
    consent = client.post(
        "/v1/consents",
        headers=headers_a,
        json={
            "provider_id": "demo_synthetic",
            "connection_id": conn["id"],
            "purpose": "Risk assessment",
            "scope": {"transactions": "ingest"},
        },
    ).json()
    client.post(
        "/v1/transactions/synthetic",
        headers=headers_a,
        json={
            "connection_id": conn["id"],
            "consent_id": consent["id"],
            "count": 15,
            "include_suspicious_patterns": True,
            "seed": 77,
        },
    )

    txns = client.get("/v1/transactions", headers=headers_a).json()["items"]
    # Pick highest-amount debit transaction (from suspicious burst/high-value)
    target_txn = max(txns, key=lambda t: t["amount_minor"])

    # Run assessment
    assess_resp = client.post(
        "/v1/risk/assess",
        headers=headers_a,
        json={"transaction_id": target_txn["id"]},
    )
    assert assess_resp.status_code == 201
    detail = assess_resp.json()
    assert detail["detection_method"] == "hybrid_rules_iforest"
    assert detail["model_version"] == "iforest-0.1.0"
    assert detail["score_type"] == "heuristic_index"
    assert "advisory only" in detail["explanation"].lower()
    assert len(detail["evidence_refs"]) >= 1

    # Rules & engine metadata endpoints
    assert len(client.get("/v1/risk/rules", headers=headers_a).json()) == 10
    assert client.get("/v1/risk/engine", headers=headers_a).json()["active_model"]["model_version"] == "iforest-0.1.0"

    # Cross-user isolation: User B cannot assess User A's transaction or read User A's assessment
    assert (
        client.post(
            "/v1/risk/assess", headers=headers_b, json={"transaction_id": target_txn["id"]}
        ).status_code
        == 403
    )
    assert client.get(f"/v1/risk/assessments/{detail['id']}", headers=headers_b).status_code == 403
    assert client.get(f"/v1/risk/assessments/{detail['id']}/findings", headers=headers_b).status_code == 403

    # Invalid transaction reference -> 404
    assert (
        client.post(
            "/v1/risk/assess", headers=headers_a, json={"transaction_id": str(uuid.uuid4())}
        ).status_code
        == 404
    )

    # Audit events recorded
    with Session(test_engine) as session:
        actions = session.scalars(select(AuditEvent.action)).all()
        assert "sentinel.model_trained" in actions
        assert "sentinel.risk_assessed" in actions
