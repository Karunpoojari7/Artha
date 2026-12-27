"""Comprehensive tests for ARTHA Model 2 — Transaction Anomaly Detection Engine."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.core.errors import ArthaError
from app.core.rate_limit import DistributedRateLimiter
from app.models import AuditEvent, BankAccount, Transaction
from app.modules.artha_anomaly_detection.baseline_service import (
    compute_baseline_snapshot,
)
from app.modules.artha_anomaly_detection.detector import detect_transaction_anomalies
from app.modules.artha_anomaly_detection.feature_extractor import (
    extract_anomaly_features,
)
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from intelligence.features import TxnRecord


def _txn(
    *,
    amount_minor: int,
    direction: str = "debit",
    counterparty: str | None = "grocery@okaxis",
    occurred_at: datetime | None = None,
    txn_type: str = "UPI",
) -> TxnRecord:
    return TxnRecord(
        id=uuid.uuid4(),
        amount_minor=amount_minor,
        direction=direction,
        transaction_type=txn_type,
        counterparty=counterparty,
        occurred_at=occurred_at or datetime(2026, 12, 20, 6, 30, tzinfo=UTC),
    )


def _reg_login(client: TestClient, email: str) -> dict[str, str]:
    reg = client.post(
        "/v1/auth/register",
        json={"email": email, "password": "StrongPassword!123"},
    )
    assert reg.status_code in (200, 201), reg.text
    tok = client.post(
        "/v1/auth/login",
        json={"identifier": email, "password": "StrongPassword!123"},
    )
    assert tok.status_code == 200, tok.text
    return {"Authorization": f"Bearer {tok.json()['access_token']}"}


def _setup_connection_and_consent(
    client: TestClient, headers: dict[str, str], test_engine
) -> tuple[str, str, str]:
    conn = client.post(
        "/v1/connections",
        headers=headers,
        json={"provider_id": "demo_synthetic"},
    )
    assert conn.status_code == 201, conn.text
    conn_id = conn.json()["id"]

    with Session(test_engine) as session:
        acc = session.scalar(
            select(BankAccount).where(BankAccount.connection_id == uuid.UUID(conn_id))
        )
        assert acc is not None
        account_id = str(acc.id)

    consent = client.post(
        "/v1/consents",
        headers=headers,
        json={
            "provider_id": "demo_synthetic",
            "connection_id": conn_id,
            "purpose": "Transaction anomaly detection",
            "scope": {"transactions": "ingest"},
        },
    )
    assert consent.status_code == 201, consent.text
    return conn_id, account_id, consent.json()["id"]


def _ingest_tx(
    client: TestClient,
    headers: dict[str, str],
    *,
    account_id: str,
    consent_id: str,
    amount_minor: int,
    occurred_at: datetime,
    direction: str = "debit",
    transaction_type: str = "UPI",
    counterparty: str = "kirana@okaxis",
    provider_transaction_id: str | None = None,
) -> dict:
    payload = {
        "account_id": account_id,
        "consent_id": consent_id,
        "amount_minor": amount_minor,
        "currency": "INR",
        "direction": direction,
        "transaction_type": transaction_type,
        "counterparty": counterparty,
        "occurred_at": occurred_at.isoformat(),
        "provider_transaction_id": provider_transaction_id or str(uuid.uuid4()),
    }
    resp = client.post("/v1/transactions", headers=headers, json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_baseline_quality_states_and_strict_temporal_isolation() -> None:
    base_ts = datetime(2026, 12, 20, 8, 0, tzinfo=UTC)  # 13:30 IST

    # 1. INSUFFICIENT_DATA (<5 transactions)
    sparse = [
        _txn(amount_minor=50_000, occurred_at=base_ts - timedelta(days=i + 1)) for i in range(3)
    ]
    snap_sparse = compute_baseline_snapshot(sparse, as_of=base_ts)
    assert snap_sparse.baseline_status == "INSUFFICIENT_DATA"
    assert snap_sparse.sample_count == 3

    # 2. BUILDING (5..14 transactions) + future leakage guard
    building = [
        _txn(amount_minor=100_000, counterparty="known@upi", occurred_at=base_ts - timedelta(days=i + 1))
        for i in range(7)
    ]
    future_tx = _txn(
        amount_minor=99_000_000,
        counterparty="future_cp@upi",
        occurred_at=base_ts + timedelta(minutes=1),
    )
    snap_building = compute_baseline_snapshot(building + [future_tx], as_of=base_ts)
    assert snap_building.baseline_status == "BUILDING"
    assert snap_building.sample_count == 7
    assert snap_building.median_amount_minor == 100_000
    assert "future_cp@upi" not in snap_building.known_counterparties

    # 3. READY (>=15 transactions)
    ready = [
        _txn(amount_minor=100_000, counterparty="known@upi", occurred_at=base_ts - timedelta(days=i + 1))
        for i in range(16)
    ]
    snap_ready = compute_baseline_snapshot(ready, as_of=base_ts)
    assert snap_ready.baseline_status == "READY"
    assert snap_ready.sample_count == 16

    # 4. STALE (>30 days since last transaction)
    stale = [
        _txn(amount_minor=100_000, occurred_at=base_ts - timedelta(days=40 + i)) for i in range(10)
    ]
    snap_stale = compute_baseline_snapshot(stale, as_of=base_ts)
    assert snap_stale.baseline_status == "STALE"


def test_all_six_anomaly_categories_and_normal_vs_anomalous() -> None:
    base_ts = datetime(2026, 12, 20, 8, 0, tzinfo=UTC)  # 13:30 IST
    history = [
        _txn(
            amount_minor=100_000,  # ₹1,000
            direction="debit",
            counterparty="trusted@okaxis",
            txn_type="UPI",
            occurred_at=base_ts - timedelta(days=i + 2),
        )
        for i in range(15)
    ]

    # Normal transaction matching baseline
    normal_target = _txn(
        amount_minor=110_000,
        direction="debit",
        counterparty="trusted@okaxis",
        txn_type="UPI",
        occurred_at=base_ts,
    )
    normal_snap = compute_baseline_snapshot(history, as_of=base_ts)
    normal_ctx = extract_anomaly_features(normal_target, history, normal_snap)
    normal_res = detect_transaction_anomalies(normal_target, normal_ctx)
    assert normal_res.status == "NORMAL"
    assert normal_res.anomaly_score is not None
    assert normal_res.anomaly_score < Decimal("25.00")

    # Highly anomalous transaction triggering all 6 categories:
    # - recent inflow 10m ago (relationship: rapid pass-through)
    # - 2 rapid peers in 15m (frequency burst)
    # - repeated new beneficiary in 24h (beneficiary)
    # - late-night 02:30 IST (timing)
    # - unseen RTGS channel (behavioral)
    # - 20x median amount (amount)
    late_night_utc = datetime(2026, 12, 20, 21, 0, tzinfo=UTC)  # 02:30 IST
    burst_history = list(history) + [
        _txn(
            amount_minor=2_000_000,
            direction="credit",
            counterparty="inflow_src@upi",
            txn_type="IMPS",
            occurred_at=late_night_utc - timedelta(minutes=10),
        ),
        _txn(
            amount_minor=200_000,
            direction="debit",
            counterparty="new_mule@upi",
            txn_type="UPI",
            occurred_at=late_night_utc - timedelta(minutes=5),
        ),
    ]
    anom_target = _txn(
        amount_minor=2_000_000,  # 20x baseline median
        direction="debit",
        counterparty="new_mule@upi",
        txn_type="RTGS",  # unseen channel
        occurred_at=late_night_utc,
    )
    anom_snap = compute_baseline_snapshot(burst_history, as_of=late_night_utc)
    anom_ctx = extract_anomaly_features(anom_target, burst_history, anom_snap)
    anom_res = detect_transaction_anomalies(anom_target, anom_ctx)

    assert anom_res.status == "HIGHLY_ANOMALOUS"
    assert anom_res.anomaly_score is not None
    assert anom_res.anomaly_score >= Decimal("60.00")
    categories = {ind.category for ind in anom_res.indicators}
    assert categories == {"amount", "frequency", "beneficiary", "timing", "behavioral", "relationship"}
    assert any("does not confirm fraud" in lim.lower() for lim in anom_res.limitations)


def test_model2_api_lifecycle_ownership_consent_and_isolation(
    client: TestClient, test_engine
) -> None:
    # Health endpoint
    health = client.get("/v1/anomalies/health")
    assert health.status_code == 200
    assert health.json()["module"] == "artha_anomaly_detection"

    headers_a = _reg_login(client, "m2_user_a@example.test")
    headers_b = _reg_login(client, "m2_user_b@example.test")

    _, acc_a, consent_a = _setup_connection_and_consent(client, headers_a, test_engine)
    _, acc_b, consent_b = _setup_connection_and_consent(client, headers_b, test_engine)

    base_ts = datetime(2026, 12, 20, 8, 0, tzinfo=UTC)

    # User A has only 2 prior transactions -> INSUFFICIENT_DATA
    for i in range(2):
        _ingest_tx(
            client,
            headers_a,
            account_id=acc_a,
            consent_id=consent_a,
            amount_minor=100_000,
            occurred_at=base_ts - timedelta(days=5 - i),
        )
    target_early = _ingest_tx(
        client,
        headers_a,
        account_id=acc_a,
        consent_id=consent_a,
        amount_minor=500_000,
        occurred_at=base_ts - timedelta(days=2),
    )

    early_resp = client.post(
        "/v1/anomalies/analyze",
        headers=headers_a,
        json={"transaction_id": target_early["id"], "scope": "account"},
    )
    assert early_resp.status_code == 201, early_resp.text
    early_data = early_resp.json()
    assert early_data["status"] == "INSUFFICIENT_DATA"
    assert early_data["anomaly_score"] is None
    assert early_data["baseline_quality"] == "INSUFFICIENT_DATA"

    # Add 5 more prior transactions for User A -> BUILDING (7 prior)
    for i in range(5):
        _ingest_tx(
            client,
            headers_a,
            account_id=acc_a,
            consent_id=consent_a,
            amount_minor=100_000,
            occurred_at=base_ts - timedelta(days=15 - i),
        )

    # User B ingests a transaction with duplicate provider_transaction_id check
    dup_id = "dup-tx-001"
    tx_b = _ingest_tx(
        client,
        headers_b,
        account_id=acc_b,
        consent_id=consent_b,
        amount_minor=50_000,
        occurred_at=base_ts,
        provider_transaction_id=dup_id,
    )
    dup_attempt = client.post(
        "/v1/transactions",
        headers=headers_b,
        json={
            "account_id": acc_b,
            "consent_id": consent_b,
            "amount_minor": 50_000,
            "currency": "INR",
            "direction": "debit",
            "transaction_type": "UPI",
            "occurred_at": base_ts.isoformat(),
            "provider_transaction_id": dup_id,
        },
    )
    assert dup_attempt.status_code == 409

    # Target anomalous transaction for User A
    target_anom = _ingest_tx(
        client,
        headers_a,
        account_id=acc_a,
        consent_id=consent_a,
        amount_minor=1_200_000,  # 12x median
        occurred_at=base_ts,
        transaction_type="NEFT",
        counterparty="unknown@upi",
    )

    # User B CANNOT analyze User A's transaction (IDOR protection)
    idor_analyze = client.post(
        "/v1/anomalies/analyze",
        headers=headers_b,
        json={"transaction_id": target_anom["id"]},
    )
    assert idor_analyze.status_code == 403

    # User A analyzes their transaction
    anom_resp = client.post(
        "/v1/anomalies/analyze",
        headers=headers_a,
        json={"transaction_id": target_anom["id"], "scope": "user"},
    )
    assert anom_resp.status_code == 201, anom_resp.text
    anom_data = anom_resp.json()
    assert anom_data["status"] in {"ANOMALOUS", "HIGHLY_ANOMALOUS"}
    assert Decimal(str(anom_data["anomaly_score"])) >= Decimal("25.00")
    assert "not confirmed fraud" in anom_data["summary_explanation"].lower()

    analysis_id = anom_data["id"]

    # User B CANNOT read User A's analysis or submit feedback
    assert client.get(f"/v1/anomalies/{analysis_id}", headers=headers_b).status_code == 403
    assert (
        client.post(
            f"/v1/anomalies/{analysis_id}/feedback",
            headers=headers_b,
            json={"verdict": "expected_activity"},
        ).status_code
        == 403
    )

    # User A's history & feedback
    hist_a = client.get("/v1/anomalies/history", headers=headers_a)
    assert hist_a.status_code == 200
    assert hist_a.json()["total"] == 2
    assert client.get("/v1/anomalies/history", headers=headers_b).json()["total"] == 0

    fb_resp = client.post(
        f"/v1/anomalies/{analysis_id}/feedback",
        headers=headers_a,
        json={"verdict": "expected_activity", "notes": "Annual insurance payment"},
    )
    assert fb_resp.status_code == 201
    assert fb_resp.json()["verdict"] == "expected_activity"

    # Baseline isolation: User B's baseline must not include User A's 8 transactions
    base_b = client.get("/v1/anomalies/baseline", headers=headers_b)
    assert base_b.status_code == 200
    assert base_b.json()["sample_count"] == 1
    assert base_b.json()["baseline_status"] == "INSUFFICIENT_DATA"

    # Revoking User A's consent blocks subsequent anomaly analysis
    rev = client.post(f"/v1/consents/{consent_a}/revoke", headers=headers_a)
    assert rev.status_code == 200
    blocked = client.post(
        "/v1/anomalies/analyze",
        headers=headers_a,
        json={"transaction_id": target_anom["id"]},
    )
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "CONSENT_REVOKED"

    # Verify canonical transactions were not duplicated and audit events were recorded
    with Session(test_engine) as session:
        tx_count = session.scalar(select(func.count(Transaction.id)))
        assert tx_count == 10  # 9 for User A + 1 for User B
        audit_actions = set(session.scalars(select(AuditEvent.action)).all())
        assert "anomaly.analyzed" in audit_actions
        assert "anomaly.feedback_submitted" in audit_actions
        assert tx_b["id"] is not None


def test_target_excluded_and_equal_timestamp_deterministic_tie_breaker() -> None:
    ts = datetime(2026, 12, 20, 10, 0, tzinfo=UTC)
    smaller_id = uuid.UUID("00000000-0000-0000-0000-000000000001")
    target_id = uuid.UUID("00000000-0000-0000-0000-000000000005")
    larger_id = uuid.UUID("00000000-0000-0000-0000-000000000009")

    prior_before = [
        _txn(amount_minor=100_000, occurred_at=ts - timedelta(days=i + 1)) for i in range(5)
    ]
    equal_smaller = TxnRecord(
        id=smaller_id,
        amount_minor=200_000,
        direction="debit",
        transaction_type="UPI",
        counterparty="smaller@upi",
        occurred_at=ts,
    )
    target = TxnRecord(
        id=target_id,
        amount_minor=9_000_000,
        direction="debit",
        transaction_type="UPI",
        counterparty="target@upi",
        occurred_at=ts,
    )
    equal_larger = TxnRecord(
        id=larger_id,
        amount_minor=8_000_000,
        direction="debit",
        transaction_type="UPI",
        counterparty="larger@upi",
        occurred_at=ts,
    )
    future_tx = _txn(amount_minor=99_000_000, counterparty="future@upi", occurred_at=ts + timedelta(seconds=1))

    all_txns = prior_before + [equal_smaller, target, equal_larger, future_tx]
    snap = compute_baseline_snapshot(all_txns, as_of=ts, exclude_transaction_id=target.id)
    # 5 strictly earlier + 1 equal-ts with smaller UUID = 6; target, equal_larger, and future_tx excluded
    assert snap.sample_count == 6
    assert "smaller@upi" in snap.known_counterparties
    assert "target@upi" not in snap.known_counterparties
    assert "larger@upi" not in snap.known_counterparties
    assert "future@upi" not in snap.known_counterparties

    ctx = extract_anomaly_features(target, all_txns, snap)
    assert ctx.base_features.history_sample_count == 6
    assert ctx.base_features.new_counterparty_flag is True


def test_user_wide_baseline_excludes_disconnected_accounts(
    client: TestClient, test_engine
) -> None:
    headers = _reg_login(client, "m2_multi_acc@example.test")
    _conn1, acc1, consent1 = _setup_connection_and_consent(client, headers, test_engine)
    conn2, acc2, consent2 = _setup_connection_and_consent(client, headers, test_engine)
    base_ts = datetime(2026, 12, 20, 8, 0, tzinfo=UTC)

    for i in range(4):
        _ingest_tx(
            client,
            headers,
            account_id=acc1,
            consent_id=consent1,
            amount_minor=100_000,
            occurred_at=base_ts - timedelta(days=i + 1),
        )
    for i in range(3):
        _ingest_tx(
            client,
            headers,
            account_id=acc2,
            consent_id=consent2,
            amount_minor=500_000,
            occurred_at=base_ts - timedelta(days=i + 1),
        )

    # Both active -> user-wide baseline sees 7 transactions
    b1 = client.post("/v1/anomalies/baseline/refresh", headers=headers, json={"window_days": 90})
    assert b1.status_code == 200
    assert b1.json()["sample_count"] == 7

    # Disconnect conn2 -> user-wide baseline excludes conn2's 3 transactions
    del_resp = client.delete(f"/v1/connections/{conn2}", headers=headers)
    assert del_resp.status_code == 200
    b2 = client.post("/v1/anomalies/baseline/refresh", headers=headers, json={"window_days": 90})
    assert b2.status_code == 200
    assert b2.json()["sample_count"] == 4
    assert b2.json()["baseline_status"] == "INSUFFICIENT_DATA"


def test_anomaly_rate_limiter_unavailable_redis_fails_closed_in_production(monkeypatch) -> None:
    limiter = DistributedRateLimiter(max_requests=5, window_seconds=60)
    monkeypatch.setenv("ARTHA_ENV", "production")
    monkeypatch.setenv("ARTHA_REDIS_URL", "")
    try:
        limiter.check("anomaly_test_user")
        raise AssertionError("Expected RATE_LIMITER_UNAVAILABLE in production without Redis")
    except ArthaError as exc:
        assert exc.code == "RATE_LIMITER_UNAVAILABLE"
        assert exc.status_code == 503

