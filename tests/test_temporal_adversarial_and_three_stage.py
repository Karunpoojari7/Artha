"""Milestone 13.3 adversarial event-time, three-stage, generalisation, and ALERT integration tests."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal

from fastapi.testclient import TestClient
from intelligence.features import (
    TxnRecord,
    compute_temporal_stage_features,
    compute_transaction_features,
)
from intelligence.rules import evaluate_deterministic_rules
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    AlertEscalation,
    AlertSourceReference,
    AuditEvent,
    BankAccount,
    RiskAssessment,
    Transaction,
    User,
)
from app.modules.artha_sentinel.service import _aggregate_rule_score


def _auth_headers(client: TestClient, test_engine, *, email: str, role: str = "analyst") -> dict[str, str]:
    client.post("/v1/auth/register", json={"email": email, "password": "StrongPassword!123"})
    if role != "customer":
        with Session(test_engine) as session:
            u = session.scalar(select(User).where(User.email == email))
            assert u is not None
            u.role = role
            session.commit()
    tok = client.post(
        "/v1/auth/login", json={"identifier": email, "password": "StrongPassword!123"}
    ).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def _txn(
    uid: str,
    dt: datetime,
    amt: int,
    cp: str = "cp_a@upi",
    direction: str = "debit",
) -> TxnRecord:
    return TxnRecord(
        id=uuid.UUID(uid),
        amount_minor=amt,
        direction=direction,
        transaction_type="UPI",
        counterparty=cp,
        occurred_at=dt,
    )


def test_event_time_adversarial_unit_scenarios() -> None:
    """Cover chronological, out-of-order, identical timestamps, duplicates, UTC/IST, and window boundaries."""
    base = datetime(2026, 6, 15, 10, 0, 0, tzinfo=UTC)
    t1 = _txn("00000000-0000-0000-0000-000000000001", base - timedelta(minutes=15), 200_000, "cp1@upi")
    t2 = _txn("00000000-0000-0000-0000-000000000002", base - timedelta(minutes=15, seconds=1), 200_000, "cp2@upi")
    target = _txn("00000000-0000-0000-0000-000000000003", base, 200_000, "cp3@upi")

    # 1 & 2 & 9: Sliding 15m boundary: t1 (exactly -900s) is IN 15m window; t2 (-901s) is OUT
    fv_chrono = compute_transaction_features(target, [t2, t1, target])
    fv_shuffled = compute_transaction_features(target, [target, t1, t2])
    assert fv_chrono.tx_count_15m == 2  # target + t1
    assert t1.id in fv_chrono.peer_ids_15m
    assert t2.id not in fv_chrono.peer_ids_15m
    assert fv_chrono.to_dict() == fv_shuffled.to_dict()

    # 4 & 5: Identical timestamps and duplicate target exclusion
    t_same = _txn("00000000-0000-0000-0000-000000000004", base, 300_000, "cp4@upi")
    fv_same_a = compute_transaction_features(target, [t_same, target, target])
    fv_same_b = compute_transaction_features(target, [target, t_same])
    assert fv_same_a.history_sample_count == 1
    assert fv_same_a.peer_ids_15m == fv_same_b.peer_ids_15m

    # 8: UTC vs IST boundary: 18:29 UTC == 23:59 IST (not unusual) vs 18:30 UTC == 00:00 IST (unusual)
    ist = timezone(timedelta(hours=5, minutes=30))
    t_2359_ist = _txn("00000000-0000-0000-0000-000000000005", datetime(2026, 6, 15, 18, 29, 0, tzinfo=UTC), 600_000)
    t_0000_ist = _txn("00000000-0000-0000-0000-000000000006", datetime(2026, 6, 16, 0, 0, 0, tzinfo=ist), 600_000)
    assert compute_transaction_features(t_2359_ist, []).unusual_hour_flag is False
    assert compute_transaction_features(t_0000_ist, []).unusual_hour_flag is True

    # Evolving cutoff strictly respects evaluation_as_of
    f1 = _txn("00000000-0000-0000-0000-000000000010", base + timedelta(minutes=5), 500_000, "cp3@upi")
    f2 = _txn("00000000-0000-0000-0000-000000000011", base + timedelta(minutes=10), 500_000, "cp3@upi")
    f3 = _txn("00000000-0000-0000-0000-000000000012", base + timedelta(minutes=25), 500_000, "cp3@upi")
    fv_evo_12m = compute_temporal_stage_features(
        target, [target, f1, f2, f3], stage="evolving", evaluation_as_of=base + timedelta(minutes=12)
    )
    assert fv_evo_12m.tx_count_15m == 3  # target + f1 + f2; f3 (+25m) excluded
    assert _aggregate_rule_score(evaluate_deterministic_rules(target, fv_evo_12m)) >= Decimal("35.00")


def test_adversarial_csv_missing_timestamp_duplicate_ids_and_alert_escalation(
    client: TestClient, test_engine
) -> None:
    """Cover missing timestamps, repeated provider_transaction_id dedup, late arrival, and ALERT escalation."""
    headers = _auth_headers(client, test_engine, email="adv133@artha.local", role="analyst")
    conn = client.post("/v1/connections", json={"provider_id": "demo_synthetic"}, headers=headers).json()
    consent = client.post(
        "/v1/consents",
        json={
            "provider_id": "demo_synthetic",
            "connection_id": conn["id"],
            "purpose": "Adversarial temporal validation",
            "scope": {"transactions": "ingest"},
        },
        headers=headers,
    ).json()

    # 7: Missing timestamp rejected safely in CSV import (422 CSV_VALIDATION_FAILED)
    bad_csv = (
        "date,amount,direction,channel,counterparty,transaction_id\n"
        ",1500.00,debit,UPI,cp@upi,TX-MISS-1\n"
    )
    bad_resp = client.post(
        "/v1/transactions/import",
        data={"connection_id": conn["id"], "consent_id": consent["id"], "commit": "true"},
        files={"file": ("missing_ts.csv", bad_csv.encode("utf-8"), "text/csv")},
        headers=headers,
    )
    assert bad_resp.status_code == 422
    assert bad_resp.json()["error"]["code"] == "CSV_VALIDATION_FAILED"

    # 6: Repeated provider_transaction_id deduplicated across duplicate CSV deliveries
    dup_csv = (
        "date,amount,direction,channel,counterparty,transaction_id\n"
        "2026-06-15T10:00:00Z,12000.00,debit,IMPS,new_cp_adv@upi,TX-DUP-1\n"
    )
    imp1 = client.post(
        "/v1/transactions/import",
        data={"connection_id": conn["id"], "consent_id": consent["id"], "commit": "true"},
        files={"file": ("dup1.csv", dup_csv.encode("utf-8"), "text/csv")},
        headers=headers,
    )
    imp2 = client.post(
        "/v1/transactions/import",
        data={"connection_id": conn["id"], "consent_id": consent["id"], "commit": "true"},
        files={"file": ("dup2.csv", dup_csv.encode("utf-8"), "text/csv")},
        headers=headers,
    )
    assert imp1.status_code == 200
    assert imp1.json()["batch"]["imported_count"] == 1
    assert imp2.json()["batch"]["duplicate_count"] == 1

    # Seed account baseline + delayed follow-on burst transactions, verify non-destructive history + ALERT escalation
    txs = client.get("/v1/transactions", headers=headers).json()["items"]
    target_id = uuid.UUID(txs[0]["id"])

    imm = client.post("/v1/risk/assess", json={"transaction_id": str(target_id)}, headers=headers)
    assert imm.status_code == 201
    imm_id = imm.json()["id"]

    with Session(test_engine) as db:
        acct = db.scalar(select(BankAccount).where(BankAccount.connection_id == uuid.UUID(conn["id"])))
        assert acct is not None
        base_ts = datetime(2026, 6, 15, 10, 0, 0, tzinfo=UTC)
        for idx, mins in enumerate((4, 8), start=1):
            db.add(
                Transaction(
                    account_id=acct.id,
                    provider_transaction_id=f"LATE-{idx}",
                    source="demo_synthetic",
                    fingerprint=f"fp-late-{idx}-{uuid.uuid4().hex[:8]}",
                    occurred_at=base_ts + timedelta(minutes=mins),
                    amount_minor=5_500_000,
                    currency="INR",
                    direction="debit",
                    transaction_type="IMPS",
                    counterparty="new_cp_adv@upi",
                    description=f"Late burst {idx}",
                )
            )
        db.commit()

    # Stage B evolving assessment & Stage C retrospective assessment
    evo = client.post(
        "/v1/risk/assess/evolving",
        json={"transaction_id": str(target_id), "evaluation_as_of": (base_ts + timedelta(minutes=15)).isoformat()},
        headers=headers,
    )
    retro = client.post("/v1/risk/assess/retrospective", json={"transaction_id": str(target_id)}, headers=headers)
    assert evo.status_code == 201
    assert retro.status_code == 201
    assert retro.json()["explanation_details"]["parent_immediate_assessment_id"] == imm_id

    # Ingest immediate & retrospective findings into ALERT -> correlates on same account/24h window & preserves evidence
    a1 = client.post("/v1/alerts/ingest/sentinel", json={"assessment_id": imm_id}, headers=headers)
    a2 = client.post("/v1/alerts/ingest/sentinel", json={"assessment_id": retro.json()["id"]}, headers=headers)
    assert a1.status_code == 201
    assert a2.status_code == 201
    alert_id = a1.json()["id"]
    assert a2.json()["id"] == alert_id

    # Escalate alert after additional retrospective evidence
    esc = client.post(
        f"/v1/alerts/{alert_id}/escalate",
        json={"reason": "Retrospective stage confirmed multi-tx rapid burst"},
        headers=headers,
    )
    assert esc.status_code == 200
    assert client.get(f"/v1/alerts/{alert_id}", headers=headers).json()["status"] == "ESCALATED"

    with Session(test_engine) as db:
        assessments = list(db.scalars(select(RiskAssessment).where(RiskAssessment.transaction_id == target_id)).all())
        assert len(assessments) == 3  # immediate + evolving + retrospective all preserved
        refs = list(db.scalars(select(AlertSourceReference).where(AlertSourceReference.alert_id == uuid.UUID(alert_id))).all())
        assert len(refs) == 2
        escs = list(db.scalars(select(AlertEscalation).where(AlertEscalation.alert_id == uuid.UUID(alert_id))).all())
        assert len(escs) >= 1
        audits = list(db.scalars(select(AuditEvent).where(AuditEvent.resource_id.in_([imm_id, evo.json()["id"], retro.json()["id"]]))).all())
        assert len(audits) == 3
