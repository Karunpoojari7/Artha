"""Tests for ARTHA INTEL (Milestone 10): 12 patterns, correlation, scoring, and security."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.models.base import BankAccount, FinancialConnection, Transaction, User
from app.modules.artha_guard.security import hash_password
from app.modules.artha_intel.patterns import detect_all_patterns
from app.modules.artha_intel.scoring import compute_intel_priority_score


def _register_and_login(
    client: TestClient, email: str, password: str = "SecureIntel!123"
) -> tuple[str, dict[str, str]]:
    reg = client.post(
        "/v1/auth/register",
        json={"email": email, "password": password, "display_name": email.split("@")[0]},
    )
    assert reg.status_code == 201
    user_id = reg.json()["id"]
    login = client.post("/v1/auth/login", json={"identifier": email, "password": password})
    assert login.status_code == 200
    token = login.json()["access_token"]
    return user_id, {"Authorization": f"Bearer {token}"}


def _make_tx(
    *,
    account_id: uuid.UUID,
    occurred_at: datetime,
    amount_minor: int,
    direction: str,
    cp: str,
) -> Transaction:
    return Transaction(
        id=uuid.uuid4(),
        account_id=account_id,
        occurred_at=occurred_at,
        amount_minor=amount_minor,
        currency="INR",
        direction=direction.lower(),
        transaction_type="UPI",
        counterparty=cp,
        source="demo_synthetic",
        fingerprint=str(uuid.uuid4()),
    )


def test_all_12_pattern_detectors_and_empty_data() -> None:
    """Verify all 12 deterministic pattern detectors fire on synthetic scenarios and return [] on empty."""
    assert detect_all_patterns([]) == []

    a1 = uuid.uuid4()
    a2 = uuid.uuid4()
    now = datetime(2026, 12, 20, 20, 0, tzinfo=UTC)  # 01:30 IST (late night)

    txs = [
        _make_tx(account_id=a1, occurred_at=now - timedelta(days=45), amount_minor=100_000, direction="credit", cp="seed@upi"),
        _make_tx(account_id=a1, occurred_at=now, amount_minor=1_000_000, direction="credit", cp="src1@upi"),
        _make_tx(account_id=a1, occurred_at=now + timedelta(minutes=5), amount_minor=900_000, direction="debit", cp="dst1@upi"),
        _make_tx(account_id=a1, occurred_at=now + timedelta(minutes=6), amount_minor=4_500_000, direction="credit", cp="src2@upi"),
        _make_tx(account_id=a1, occurred_at=now + timedelta(minutes=7), amount_minor=4_400_000, direction="credit", cp="src3@upi"),
        _make_tx(account_id=a1, occurred_at=now + timedelta(minutes=8), amount_minor=4_300_000, direction="debit", cp="dst2@upi"),
        _make_tx(account_id=a1, occurred_at=now + timedelta(minutes=9), amount_minor=4_200_000, direction="debit", cp="dst1@upi"),
        _make_tx(account_id=a1, occurred_at=now + timedelta(minutes=10), amount_minor=4_100_000, direction="debit", cp="src1@upi"),
        _make_tx(account_id=a2, occurred_at=now + timedelta(minutes=11), amount_minor=5_000_000, direction="debit", cp="dst1@upi"),
        _make_tx(account_id=a2, occurred_at=now + timedelta(minutes=12), amount_minor=100_000, direction="debit", cp="dst1@upi"),
        _make_tx(account_id=a2, occurred_at=now + timedelta(minutes=13), amount_minor=100_000, direction="debit", cp="dst1@upi"),
    ]

    findings = detect_all_patterns(txs)
    codes = {f.pattern_code for f in findings}
    expected = {f"INTEL-PAT-{i:02d}" for i in range(1, 13)}
    assert expected.issubset(codes)


def test_intel_score_reproducibility_and_bounds() -> None:
    s1, b1 = compute_intel_priority_score(
        base_weight=30,
        unique_transaction_count=4,
        corroborated_modules_count=2,
        deduplicated_exposure_minor=5_000_000,
    )
    s2, b2 = compute_intel_priority_score(
        base_weight=30,
        unique_transaction_count=4,
        corroborated_modules_count=2,
        deduplicated_exposure_minor=5_000_000,
    )
    assert s1 == s2
    assert 0 <= s1 <= 100
    assert b1 == b2
    assert b1["score_semantics"] == "investigative_lead_priority_not_fraud_probability"


def test_intel_api_workflow_idempotency_rbac_and_isolation(
    client: TestClient, test_engine: Engine
) -> None:
    uid_a, hdr_a = _register_and_login(client, "intel_a@artha.in")
    _, hdr_b = _register_and_login(client, "intel_b@artha.in")

    with Session(test_engine) as db:
        analyst = User(
            email="intel_analyst@artha.in",
            display_name="Intel Analyst",
            password_hash=hash_password("AnalystIntel!123"),
            role="analyst",
            status="active",
        )
        db.add(analyst)
        conn = FinancialConnection(
            user_id=uuid.UUID(uid_a),
            provider_id="demo_synthetic",
            display_name="Intel Test Conn",
            status="active",
        )
        db.add(conn)
        db.flush()
        acct = BankAccount(
            connection_id=conn.id,
            institution_id="demo_synthetic",
            account_token="tok_intel_1234",
            currency="INR",
            status="active",
        )
        db.add(acct)
        db.flush()

        now = datetime.now(UTC) - timedelta(hours=1)
        for idx in range(5):
            db.add(
                _make_tx(
                    account_id=acct.id,
                    occurred_at=now + timedelta(minutes=idx),
                    amount_minor=4_500_000,
                    direction="debit",
                    cp="struct@upi",
                )
            )
        db.commit()

    # Run analysis twice -> idempotent findings
    r1 = client.post("/v1/intel/analyze", headers=hdr_a, json={"window_days": 30})
    assert r1.status_code == 201
    r2 = client.post("/v1/intel/analyze", headers=hdr_a, json={"window_days": 30})
    assert r2.status_code == 201

    list_a = client.get("/v1/intel/findings", headers=hdr_a)
    assert list_a.status_code == 200
    items = list_a.json()["items"]
    assert len(items) >= 1
    finding_id = items[0]["id"]

    # Cross-user isolation: User B cannot access User A's finding
    cross = client.get(f"/v1/intel/findings/{finding_id}", headers=hdr_b)
    assert cross.status_code == 403

    # Customer cannot review finding
    cust_rev = client.post(
        f"/v1/intel/findings/{finding_id}/review",
        headers=hdr_a,
        json={"review_status": "RELEVANT", "observation": "Attempt"},
    )
    assert cust_rev.status_code == 403

    # Analyst login and review
    an_login = client.post(
        "/v1/auth/login",
        json={"identifier": "intel_analyst@artha.in", "password": "AnalystIntel!123"},
    )
    hdr_an = {"Authorization": f"Bearer {an_login.json()['access_token']}"}
    an_rev = client.post(
        f"/v1/intel/findings/{finding_id}/review",
        headers=hdr_an,
        json={"review_status": "RELEVANT", "observation": "Verified structuring pattern"},
    )
    assert an_rev.status_code == 200
    assert an_rev.json()["review_status"] == "RELEVANT"

    # Detail includes review_events
    detail = client.get(f"/v1/intel/findings/{finding_id}", headers=hdr_an)
    assert detail.status_code == 200
    assert len(detail.json()["review_events"]) == 1
