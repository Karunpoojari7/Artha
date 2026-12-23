"""Milestone 13.2 verification: temporal detection, event-time sequencing, ablation, ALERT, TRACE, and explanations."""

from __future__ import annotations

import csv
import json
import uuid
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from fastapi.testclient import TestClient
from intelligence.features import (
    TxnRecord,
    compute_temporal_stage_features,
    compute_transaction_features,
)
from intelligence.rules import RULE_CATALOG, evaluate_deterministic_rules
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Alert,
    AlertSourceReference,
    BankAccount,
    FinancialConnection,
    Transaction,
    User,
)
from app.modules.artha_sentinel.service import _aggregate_rule_score

CHALLENGE_DIR = Path(__file__).resolve().parents[1] / "datasets" / "temporal_challenge"
ALERT_THRESHOLD = Decimal("35.00")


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


def _load_challenge_dataset() -> tuple[list[dict[str, str]], dict[str, dict[str, object]]]:
    with (CHALLENGE_DIR / "transactions.csv").open("r", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    labels = json.loads((CHALLENGE_DIR / "ground_truth_labels.json").read_text(encoding="utf-8"))
    return rows, labels


def test_event_time_sequencing_and_timezone_determinism() -> None:
    """Validate identical timestamps, out-of-order history, duplicates, and IST conversion."""
    ist = timezone(timedelta(hours=5, minutes=30))
    # 2026-05-10 02:30:00 IST == 2026-05-09 21:00:00 UTC (unusual hour in IST)
    t_ist = datetime(2026, 5, 10, 2, 30, 0, tzinfo=ist)
    t_utc = datetime(2026, 5, 9, 21, 0, 0, tzinfo=UTC)
    t_naive = datetime(2026, 5, 9, 21, 0, 0)

    target_id = uuid.UUID("00000000-0000-0000-0000-000000000003")
    peer_a = TxnRecord(
        id=uuid.UUID("00000000-0000-0000-0000-000000000001"),
        amount_minor=100_000,
        direction="debit",
        transaction_type="UPI",
        counterparty="cp_a@upi",
        occurred_at=t_utc,
    )
    peer_b = TxnRecord(
        id=uuid.UUID("00000000-0000-0000-0000-000000000002"),
        amount_minor=200_000,
        direction="debit",
        transaction_type="UPI",
        counterparty="cp_b@upi",
        occurred_at=t_naive,
    )
    target_ist = TxnRecord(
        id=target_id,
        amount_minor=600_000,
        direction="debit",
        transaction_type="UPI",
        counterparty="cp_c@upi",
        occurred_at=t_ist,
    )

    fv_order_1 = compute_transaction_features(target_ist, [peer_a, peer_b, target_ist])
    fv_order_2 = compute_transaction_features(target_ist, [target_ist, peer_b, peer_a])

    assert fv_order_1.hour_of_day_ist == 2
    assert fv_order_1.unusual_hour_flag is True
    assert fv_order_1.to_dict() == fv_order_2.to_dict()
    assert fv_order_1.peer_ids_15m == fv_order_2.peer_ids_15m
    assert fv_order_1.history_sample_count == 2  # target excluded


def test_temporal_challenge_immediate_vs_retrospective_and_ablation() -> None:
    """Measure immediate vs retrospective performance separately and run 10-rule ablation."""
    rows, labels = _load_challenge_dataset()
    by_account: dict[str, list[TxnRecord]] = {}
    ref_to_uuid: dict[str, uuid.UUID] = {}
    uuid_to_ref: dict[uuid.UUID, str] = {}

    for row in rows:
        uid = uuid.uuid5(uuid.NAMESPACE_DNS, row["tx_ref"])
        ref_to_uuid[row["tx_ref"]] = uid
        uuid_to_ref[uid] = row["tx_ref"]
        rec = TxnRecord(
            id=uid,
            amount_minor=int(row["amount_minor"]),
            direction=row["direction"],
            transaction_type=row["transaction_type"],
            counterparty=row["counterparty"],
            occurred_at=datetime.fromisoformat(row["occurred_at"]),
        )
        by_account.setdefault(row["account_key"], []).append(rec)

    def eval_stage(stage: str, disabled_rule: str | None = None) -> dict[str, object]:
        tp = fp = tn = fn = 0
        flagged_accounts: set[str] = set()
        suspicious_accounts: set[str] = set()
        delays_min: list[float] = []
        rule_hits: dict[str, int] = {r.rule_id: 0 for r in RULE_CATALOG}
        rule_tp_hits: dict[str, int] = {r.rule_id: 0 for r in RULE_CATALOG}

        for acc_key, recs in by_account.items():
            recs_sorted = sorted(recs, key=lambda r: (r.occurred_at, str(r.id)))
            first_susp_ts: datetime | None = None
            first_det_ts: datetime | None = None

            for rec in recs_sorted:
                tx_ref = uuid_to_ref[rec.id]
                is_susp = bool(labels[tx_ref]["is_suspicious"])
                if is_susp:
                    suspicious_accounts.add(acc_key)
                    if first_susp_ts is None:
                        first_susp_ts = rec.occurred_at

                fv = compute_temporal_stage_features(rec, recs_sorted, stage=stage)
                findings = [
                    f
                    for f in evaluate_deterministic_rules(rec, fv)
                    if f.rule_id != disabled_rule
                ]
                score = _aggregate_rule_score(findings)
                pred = score >= ALERT_THRESHOLD

                for f in findings:
                    rule_hits[f.rule_id] += 1
                    if is_susp:
                        rule_tp_hits[f.rule_id] += 1

                if pred:
                    flagged_accounts.add(acc_key)
                    if is_susp and first_det_ts is None:
                        first_det_ts = rec.occurred_at

                if is_susp and pred:
                    tp += 1
                elif not is_susp and pred:
                    fp += 1
                elif not is_susp and not pred:
                    tn += 1
                else:
                    fn += 1

            if first_susp_ts is not None and first_det_ts is not None:
                delays_min.append((first_det_ts - first_susp_ts).total_seconds() / 60.0)

        precision = tp / (tp + fp) if (tp + fp) else 0.0
        recall = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
        return {
            "tp": tp,
            "fp": fp,
            "tn": tn,
            "fn": fn,
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
            "account_recall": len(flagged_accounts & suspicious_accounts) / len(suspicious_accounts),
            "false_alerts_per_account": fp / len(by_account),
            "false_alerts_per_1000_tx": (fp / len(rows)) * 1000.0,
            "avg_detection_delay_min": sum(delays_min) / len(delays_min) if delays_min else 0.0,
            "rule_hits": rule_hits,
            "rule_tp_hits": rule_tp_hits,
        }

    imm = eval_stage("immediate")
    retro = eval_stage("retrospective")

    # Separate immediate vs retrospective verification:
    # Immediate catches follow-on burst & pass-through with 0 FP, while burst-onset transactions
    # score below 35 immediately and are elevated in retrospective/evolving stage.
    assert imm["fp"] == 0
    assert imm["tp"] >= 8
    assert imm["fn"] >= 2
    assert retro["fp"] == 0
    assert retro["tp"] >= imm["tp"]
    assert retro["recall"] > imm["recall"]
    assert retro["account_recall"] == 1.0

    # Leave-one-out ablation across all 10 rules
    for rule_def in RULE_CATALOG:
        ablated = eval_stage("retrospective", disabled_rule=rule_def.rule_id)
        assert ablated["f1"] <= retro["f1"] + 1e-9


def test_non_destructive_temporal_stages_and_analyst_explanations(
    client: TestClient, test_engine
) -> None:
    """Verify Stage A/B/C APIs preserve immediate assessments and return structured explanations."""
    headers = _auth_headers(client, test_engine, email="temporal.analyst@artha.local", role="analyst")
    conn_resp = client.post(
        "/v1/connections",
        json={"provider_id": "demo_synthetic"},
        headers=headers,
    )
    assert conn_resp.status_code == 201
    conn_id = uuid.UUID(conn_resp.json()["id"])

    with Session(test_engine) as db_session:
        conn_row = db_session.get(FinancialConnection, conn_id)
        assert conn_row is not None
        acct = BankAccount(
            connection_id=conn_id,
            institution_id="SYNTH_BANK",
            account_token="TC-API-ACCT-1",
            currency="INR",
        )
        db_session.add(acct)
        db_session.flush()
        acct_id = acct.id

        base = datetime(2026, 5, 11, 8, 0, 0, tzinfo=UTC)
        for i in range(6):
            db_session.add(
                Transaction(
                    account_id=acct_id,
                    provider_transaction_id=f"BASE-{i}",
                    source="demo_synthetic",
                    fingerprint=f"fp-base-{i}-{uuid.uuid4().hex[:8]}",
                    occurred_at=base - timedelta(days=6 - i),
                    amount_minor=450_000,
                    currency="INR",
                    direction="debit",
                    transaction_type="UPI",
                    counterparty=f"known_cp_{i % 2}@upi",
                    description="Baseline",
                )
            )

        burst_0 = Transaction(
            account_id=acct_id,
            provider_transaction_id="BURST-0",
            source="demo_synthetic",
            fingerprint=f"fp-b0-{uuid.uuid4().hex[:8]}",
            occurred_at=base,
            amount_minor=1_200_000,
            currency="INR",
            direction="debit",
            transaction_type="IMPS",
            counterparty="new_mule_99@upi",
            description="Burst onset",
        )
        db_session.add(burst_0)
        db_session.commit()
        burst_0_id = burst_0.id

    # Stage A: Immediate assessment at t0
    imm_resp = client.post("/v1/risk/assess", json={"transaction_id": str(burst_0_id)}, headers=headers)
    assert imm_resp.status_code == 201
    imm_body = imm_resp.json()
    assert imm_body["assessment_stage"] == "immediate"
    assert imm_body["is_retrospective"] is False
    assert Decimal(imm_body["score"]) < ALERT_THRESHOLD
    assert imm_body["explanation_details"] is not None
    assert imm_body["explanation_details"]["assessment_stage"] == "immediate"

    # Follow-on burst transactions arrive within 10 minutes
    with Session(test_engine) as db_session:
        for idx, mins in enumerate((4, 9), start=1):
            db_session.add(
                Transaction(
                    account_id=acct_id,
                    provider_transaction_id=f"BURST-{idx}",
                    source="demo_synthetic",
                    fingerprint=f"fp-b{idx}-{uuid.uuid4().hex[:8]}",
                    occurred_at=base + timedelta(minutes=mins),
                    amount_minor=1_900_000,
                    currency="INR",
                    direction="debit",
                    transaction_type="IMPS",
                    counterparty="new_mule_99@upi",
                    description=f"Burst follow {idx}",
                )
            )
        db_session.commit()

    # Stage B: Evolving assessment
    evo_resp = client.post(
        "/v1/risk/assess/evolving",
        json={"transaction_id": str(burst_0_id), "evaluation_as_of": (base + timedelta(minutes=15)).isoformat()},
        headers=headers,
    )
    assert evo_resp.status_code == 201
    evo_body = evo_resp.json()
    assert evo_body["assessment_stage"] == "evolving"
    assert Decimal(evo_body["score"]) >= ALERT_THRESHOLD

    # Stage C: Retrospective assessment
    retro_resp = client.post(
        "/v1/risk/assess/retrospective",
        json={"transaction_id": str(burst_0_id)},
        headers=headers,
    )
    assert retro_resp.status_code == 201
    retro_body = retro_resp.json()
    assert retro_body["assessment_stage"] == "retrospective"
    assert retro_body["is_retrospective"] is True
    assert retro_body["explanation"].startswith("[RETROSPECTIVE]")
    assert retro_body["explanation_details"]["parent_immediate_assessment_id"] == imm_body["id"]
    assert len(retro_body["explanation_details"]["contributing_transaction_ids"]) >= 3

    # Original immediate assessment remains untouched
    orig_check = client.get(f"/v1/risk/assessments/{imm_body['id']}", headers=headers)
    assert orig_check.status_code == 200
    assert orig_check.json()["score"] == imm_body["score"]
    assert orig_check.json()["assessed_at"] == imm_body["assessed_at"]


def test_alert_correlation_and_trace_temporal_trails(
    client: TestClient, test_engine
) -> None:
    """Validate ALERT 24h correlation/dedup/lifecycle and TRACE temporal money trails."""
    headers = _auth_headers(client, test_engine, email="corr.analyst@artha.local", role="analyst")
    conn_resp = client.post(
        "/v1/connections",
        json={"provider_id": "demo_synthetic"},
        headers=headers,
    )
    conn_id = uuid.UUID(conn_resp.json()["id"])
    with Session(test_engine) as db_session:
        conn_row = db_session.get(FinancialConnection, conn_id)
        assert conn_row is not None
        acct = BankAccount(
            connection_id=conn_id,
            institution_id="SYNTH_BANK",
            account_token="TC-CORR-ACCT",
            currency="INR",
        )
        db_session.add(acct)
        db_session.flush()

        t0 = datetime(2026, 5, 12, 9, 0, 0, tzinfo=UTC)
        tx1 = Transaction(
            account_id=acct.id,
            provider_transaction_id="TR-1",
            source="demo_synthetic",
            fingerprint=f"fp-tr1-{uuid.uuid4().hex[:8]}",
            occurred_at=t0,
            amount_minor=6_000_000,
            currency="INR",
            direction="credit",
            transaction_type="NEFT",
            counterparty="source_hub@upi",
            description="Inflow",
        )
        tx2 = Transaction(
            account_id=acct.id,
            provider_transaction_id="TR-2",
            source="demo_synthetic",
            fingerprint=f"fp-tr2-{uuid.uuid4().hex[:8]}",
            occurred_at=t0 + timedelta(minutes=10),
            amount_minor=5_500_000,
            currency="INR",
            direction="debit",
            transaction_type="IMPS",
            counterparty="mule_dest@upi",
            description="Pass-through outflow",
        )
        db_session.add_all([tx1, tx2])
        db_session.commit()
        tx2_id = tx2.id

    a2 = client.post("/v1/risk/assess", json={"transaction_id": str(tx2_id)}, headers=headers).json()
    # Ingest same SENTINEL finding twice -> single alert, deduplicated source reference
    ing1 = client.post("/v1/alerts/ingest/sentinel", json={"assessment_id": a2["id"]}, headers=headers)
    ing2 = client.post("/v1/alerts/ingest/sentinel", json={"assessment_id": a2["id"]}, headers=headers)
    assert ing1.status_code == 201
    assert ing2.status_code == 201
    assert ing1.json()["id"] == ing2.json()["id"]

    with Session(test_engine) as db_session:
        refs = list(
            db_session.scalars(
                select(AlertSourceReference).where(AlertSourceReference.alert_id == uuid.UUID(ing1.json()["id"]))
            ).all()
        )
        assert len(refs) == 1

    # Build TRACE graph and run forward/backward temporal trails
    gb = client.post("/v1/trace/graph/build", json={}, headers=headers)
    assert gb.status_code == 201
    entities = client.get("/v1/trace/graph/nodes?entity_type=account", headers=headers).json()
    assert len(entities) >= 1
    acct_entity_id = entities[0]["id"]

    fwd = client.post(
        "/v1/trace/forward",
        json={"entity_id": acct_entity_id, "max_hops": 2, "max_paths": 10},
        headers=headers,
    )
    bwd = client.post(
        "/v1/trace/backward",
        json={"entity_id": acct_entity_id, "max_hops": 2, "max_paths": 10},
        headers=headers,
    )
    assert fwd.status_code == 200
    assert bwd.status_code == 200
    assert fwd.json()["path_count"] >= 1
    assert bwd.json()["path_count"] >= 1
    assert len(fwd.json()["paths"]) >= 1
    assert len(bwd.json()["paths"]) >= 1

    # Acknowledge then dismiss alert, then re-ingest late finding -> must NOT silently reopen dismissed alert
    ack = client.post(f"/v1/alerts/{ing1.json()['id']}/acknowledge", headers=headers)
    assert ack.status_code == 200
    dis = client.post(
        f"/v1/alerts/{ing1.json()['id']}/dismiss",
        json={"reason": "Verified synthetic test alert"},
        headers=headers,
    )
    assert dis.status_code == 200
    assert dis.json()["status"] == "DISMISSED"
    re_ing = client.post("/v1/alerts/ingest/sentinel", json={"assessment_id": a2["id"]}, headers=headers)
    assert re_ing.status_code == 201
    with Session(test_engine) as db_session:
        assert db_session.get(Alert, uuid.UUID(ing1.json()["id"])).status == "DISMISSED"
