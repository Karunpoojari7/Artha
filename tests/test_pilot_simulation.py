"""Milestone 13: Institutional Pilot Simulation & Financial Crime Validation."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.models.base import AuditEvent, User
from app.modules.artha_guard.security import hash_password

PILOT_DIR = Path(__file__).resolve().parents[1] / "datasets" / "pilot"
SCENARIOS = [
    "scenario_a_mule_activity",
    "scenario_b_layered_money_trail",
    "scenario_c_account_takeover",
    "scenario_d_merchant_anomalies",
    "scenario_e_benign_activity",
]


def _setup_user(client: TestClient, email: str, password: str = "PilotUser!123") -> tuple[str, dict[str, str]]:
    reg = client.post(
        "/v1/auth/register",
        json={"email": email, "password": password, "display_name": email.split("@")[0]},
    )
    assert reg.status_code == 201
    login = client.post("/v1/auth/login", json={"identifier": email, "password": password})
    assert login.status_code == 200
    return reg.json()["id"], {"Authorization": f"Bearer {login.json()['access_token']}"}


def _import_scenario_csv(
    client: TestClient, hdr: dict[str, str], scenario_dir: Path, label: str
) -> tuple[str, str, list[dict[str, object]]]:
    conn = client.post(
        "/v1/connections",
        headers=hdr,
        json={"provider_id": "csv_statement", "display_name": label},
    )
    assert conn.status_code == 201
    conn_id = conn.json()["id"]

    consent = client.post(
        "/v1/consents",
        headers=hdr,
        json={
            "provider_id": "csv_statement",
            "connection_id": conn_id,
            "purpose": f"Pilot validation: {label}",
            "scope": {"transactions": "ingest"},
        },
    )
    assert consent.status_code == 201
    consent_id = consent.json()["id"]

    csv_bytes = (scenario_dir / "transactions.csv").read_bytes()
    imp = client.post(
        "/v1/transactions/import",
        headers=hdr,
        data={"connection_id": conn_id, "consent_id": consent_id, "commit": "true"},
        files={"file": ("transactions.csv", csv_bytes, "text/csv")},
    )
    assert imp.status_code == 200
    txs = client.get("/v1/transactions?limit=100&offset=0", headers=hdr).json()["items"]
    return conn_id, consent_id, txs


def test_pilot_sentinel_evaluation_and_trace_validation(client: TestClient) -> None:
    """Evaluate SENTINEL deterministic rules & TRACE graph across Scenarios A-E."""
    total_tp = total_fp = total_tn = total_fn = 0

    for idx, sc_name in enumerate(SCENARIOS):
        sc_dir = PILOT_DIR / sc_name
        gt = json.loads((sc_dir / "ground_truth.json").read_text(encoding="utf-8"))
        labels: dict[str, str] = gt["labels"]

        _, hdr = _setup_user(client, f"pilot_eval_{idx}@artha.in")
        _, _, txs = _import_scenario_csv(client, hdr, sc_dir, sc_name)
        assert len(txs) == gt["total_transactions"]

        tp = fp = tn = fn = 0
        for tx in txs:
            provider_tx_id = tx["provider_transaction_id"]
            expected = labels[provider_tx_id]
            assess = client.post(
                "/v1/risk/assess",
                headers=hdr,
                json={"transaction_id": tx["id"]},
            )
            assert assess.status_code == 201
            body = assess.json()
            assert body["score_type"] == "heuristic_index"
            predicted_suspicious = float(body["score"]) >= 35 or body["risk_level"] in {
                "MEDIUM",
                "HIGH",
                "CRITICAL",
            }
            if expected == "suspicious" and predicted_suspicious:
                tp += 1
            elif expected == "benign" and predicted_suspicious:
                fp += 1
            elif expected == "benign" and not predicted_suspicious:
                tn += 1
            else:
                fn += 1

        total_tp += tp
        total_fp += fp
        total_tn += tn
        total_fn += fn
        prec = tp / (tp + fp) if (tp + fp) else 1.0
        rec = tp / (tp + fn) if (tp + fn) else 1.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0
        print(f"[PILOT-EVAL] {sc_name}: TP={tp} FP={fp} TN={tn} FN={fn} P={prec:.2f} R={rec:.2f} F1={f1:.2f}")

        # TRACE validation for each scenario
        build = client.post("/v1/trace/graph/build", headers=hdr)
        assert build.status_code == 201
        nodes_raw = client.get("/v1/trace/graph/nodes?limit=50", headers=hdr).json()
        nodes = nodes_raw if isinstance(nodes_raw, list) else nodes_raw["items"]
        edges_raw = client.get("/v1/trace/graph/edges?limit=100", headers=hdr).json()
        edges = edges_raw if isinstance(edges_raw, list) else edges_raw["items"]
        assert len(nodes) >= 1
        assert len(edges) >= 1
        for edge in edges:
            refs = (
                edge.get("supporting_tx_ids")
                or edge.get("supporting_tx_refs")
                or edge.get("supporting_transaction_ids")
                or []
            )
            assert len(refs) >= 1 or int(edge.get("transaction_count", 0)) >= 1

        # Bounded forward & backward trace from primary account node
        acct_nodes = [n for n in nodes if n["entity_type"] == "ACCOUNT"]
        if acct_nodes:
            fwd = client.post(
                "/v1/trace/forward",
                headers=hdr,
                json={"entity_id": acct_nodes[0]["id"], "max_hops": 3},
            )
            assert fwd.status_code == 200
            bwd = client.post(
                "/v1/trace/backward",
                headers=hdr,
                json={"entity_id": acct_nodes[0]["id"], "max_hops": 3},
            )
            assert bwd.status_code == 200

    overall_p = total_tp / (total_tp + total_fp) if (total_tp + total_fp) else 0.0
    overall_r = total_tp / (total_tp + total_fn) if (total_tp + total_fn) else 0.0
    overall_f1 = (
        2 * overall_p * overall_r / (overall_p + overall_r)
        if (overall_p + overall_r)
        else 0.0
    )
    print(
        f"[PILOT-OVERALL] TP={total_tp} FP={total_fp} TN={total_tn} FN={total_fn} "
        f"P={overall_p:.2f} R={overall_r:.2f} F1={overall_f1:.2f}"
    )
    assert total_tp > 0
    assert total_fp == 0
    assert overall_r >= 0.65


def test_pilot_e2e_workflow_and_failure_modes(
    client: TestClient, test_engine: Engine
) -> None:
    """Validate complete investigator workflow plus negative/security failure scenarios."""
    _, hdr_a = _setup_user(client, "pilot_owner@artha.in")
    _, hdr_b = _setup_user(client, "pilot_other@artha.in")

    with Session(test_engine) as db:
        db.add(
            User(
                email="pilot_analyst@artha.in",
                display_name="Pilot Lead Analyst",
                password_hash=hash_password("PilotAnalyst!123"),
                role="analyst",
                status="active",
            )
        )
        db.commit()
    an_login = client.post(
        "/v1/auth/login",
        json={"identifier": "pilot_analyst@artha.in", "password": "PilotAnalyst!123"},
    )
    hdr_an = {"Authorization": f"Bearer {an_login.json()['access_token']}"}

    sc_dir = PILOT_DIR / "scenario_a_mule_activity"
    conn_id, consent_id, txs = _import_scenario_csv(client, hdr_a, sc_dir, "Pilot Mule Conn")

    # Duplicate CSV import produces 0 new transactions
    dup_imp = client.post(
        "/v1/transactions/import",
        headers=hdr_a,
        data={"connection_id": conn_id, "consent_id": consent_id, "commit": "true"},
        files={"file": ("transactions.csv", (sc_dir / "transactions.csv").read_bytes(), "text/csv")},
    )
    assert dup_imp.status_code == 200
    assert dup_imp.json()["batch"]["duplicate_count"] == len(txs)

    # Revoke consent -> subsequent import fails
    rev = client.post(f"/v1/consents/{consent_id}/revoke", headers=hdr_a)
    assert rev.status_code == 200
    blocked_imp = client.post(
        "/v1/transactions/import",
        headers=hdr_a,
        data={"connection_id": conn_id, "consent_id": consent_id, "commit": "true"},
        files={"file": ("transactions.csv", (sc_dir / "transactions.csv").read_bytes(), "text/csv")},
    )
    assert blocked_imp.status_code in {403, 422}

    # Assess last suspicious tx -> ingest alert -> repeat ingest idempotent
    suspect_tx = txs[-1]
    assess = client.post("/v1/risk/assess", headers=hdr_a, json={"transaction_id": suspect_tx["id"]})
    assert assess.status_code == 201
    assess_id = assess.json()["id"]

    alert_1 = client.post("/v1/alerts/ingest/sentinel", headers=hdr_a, json={"assessment_id": assess_id})
    assert alert_1.status_code in {200, 201}
    alert_id = alert_1.json()["id"]
    alert_2 = client.post("/v1/alerts/ingest/sentinel", headers=hdr_a, json={"assessment_id": assess_id})
    assert alert_2.json()["id"] == alert_id

    # Cross-user denial on alert & case
    assert client.get(f"/v1/alerts/{alert_id}", headers=hdr_b).status_code == 403

    # Create RESPONSE case, upload encrypted evidence, invalid transition rejected, generate report
    case_resp = client.post(
        "/v1/cases",
        headers=hdr_an,
        json={
            "title": "Pilot Mule Investigation",
            "description": "Investigating Scenario A rapid fan-in/fan-out activity.",
            "category": "MULE_NETWORK",
            "severity": "HIGH",
            "priority_level": "P2",
            "alert_ids": [alert_id],
        },
    )
    assert case_resp.status_code == 201
    case_id = case_resp.json()["id"]
    assert client.get(f"/v1/cases/{case_id}", headers=hdr_b).status_code == 403

    # Invalid lifecycle transition (OPEN -> CLOSED directly without conclusion/flow)
    bad_tr = client.post(
        f"/v1/cases/{case_id}/status",
        headers=hdr_an,
        json={"to_status": "CLOSED", "reason": "Skip workflow"},
    )
    assert bad_tr.status_code == 409

    ev = client.post(
        f"/v1/cases/{case_id}/evidence/upload",
        headers=hdr_an,
        data={
            "category": "document",
            "title": "Pilot Statement Extract",
            "description": "Synthetic extract for Scenario A",
            "access_classification": "internal",
        },
        files={"file": ("pilot_extract.txt", b"Synthetic Scenario A evidence", "text/plain")},
    )
    assert ev.status_code == 201
    assert client.get(f"/v1/cases/{case_id}/evidence/{ev.json()['id']}/download", headers=hdr_b).status_code == 403

    rep = client.get(f"/v1/cases/{case_id}/report", headers=hdr_an)
    assert rep.status_code == 200
    rep_data = rep.json()
    assert rep_data["case_id"] == case_id
    ev_list = rep_data.get("evidence_summary") or rep_data.get("evidence_items") or []
    assert len(ev_list) == 1
    assert ev_list[0].get("integrity_status") == "verified" or ev_list[0].get("sha256_hash")

    # Audit event completeness check
    with Session(test_engine) as db:
        all_actions = set(db.scalars(select(AuditEvent.action)).all())
        assert "auth.login_success" in all_actions
        assert "consent.revoked" in all_actions
        assert "alert.sentinel_ingested" in all_actions
        assert len(all_actions) >= 4
