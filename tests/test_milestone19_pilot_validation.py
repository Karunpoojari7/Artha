"""Milestone 19 end-to-end 7-module pilot validation (GUARD -> CONNECT -> SENTINEL -> TRACE -> ALERT -> RESPONSE -> INTEL)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from scripts.run_milestone19_pilot_eval import evaluate_pilot
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import BankAccount, Transaction, User


def _auth(client: TestClient, test_engine, *, email: str, role: str = "analyst") -> dict[str, str]:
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


def test_pilot_10_scenario_metrics_and_full_7_module_investigation(
    client: TestClient, test_engine
) -> None:
    """Validate 10-scenario SENTINEL metrics and full 7-module investigation lifecycle."""
    eval_res = evaluate_pilot()
    assert eval_res["immediate"]["account_recall"] == 1.0
    assert eval_res["evolving_15m"]["recall"] == 1.0
    assert eval_res["retrospective"]["f1"] >= 0.94

    # 1. GUARD: register & authenticate analyst
    headers = _auth(client, test_engine, email="pilot_analyst@artha.local", role="analyst")

    # 2. CONNECT: connection + consent + synthetic mule/pass-through transactions
    conn = client.post("/v1/connections", json={"provider_id": "demo_synthetic"}, headers=headers).json()
    consent = client.post(
        "/v1/consents",
        json={
            "provider_id": "demo_synthetic",
            "connection_id": conn["id"],
            "purpose": "Milestone 19 pilot validation",
            "scope": {"transactions": "ingest"},
        },
        headers=headers,
    ).json()
    assert consent["status"] == "active"

    with Session(test_engine) as db:
        acct = BankAccount(
            connection_id=uuid.UUID(conn["id"]),
            institution_id="SYNTH_BANK",
            account_token="M19-PILOT-ACCT",
            currency="INR",
        )
        db.add(acct)
        db.flush()
        t0 = datetime.now(UTC) - timedelta(minutes=20)
        tx_in = Transaction(
            account_id=acct.id,
            provider_transaction_id="M19-IN-1",
            source="demo_synthetic",
            fingerprint=f"fp-m19-in-{uuid.uuid4().hex[:8]}",
            occurred_at=t0,
            amount_minor=5_000_000,
            currency="INR",
            direction="credit",
            transaction_type="UPI",
            counterparty="victim_a@upi",
            description="Synthetic inflow",
        )
        tx_out = Transaction(
            account_id=acct.id,
            provider_transaction_id="M19-OUT-1",
            source="demo_synthetic",
            fingerprint=f"fp-m19-out-{uuid.uuid4().hex[:8]}",
            occurred_at=t0 + timedelta(minutes=8),
            amount_minor=4_600_000,
            currency="INR",
            direction="debit",
            transaction_type="IMPS",
            counterparty="mule_hub_m19@upi",
            description="Synthetic rapid pass-through",
        )
        db.add_all([tx_in, tx_out])
        db.commit()
        tx_out_id = tx_out.id

    # 3. SENTINEL: immediate & retrospective assessment
    imm = client.post("/v1/risk/assess", json={"transaction_id": str(tx_out_id)}, headers=headers)
    retro = client.post(
        "/v1/risk/assess/retrospective",
        json={"transaction_id": str(tx_out_id)},
        headers=headers,
    )
    assert imm.status_code == 201
    assert retro.status_code == 201
    assert imm.json()["score_type"] == "heuristic_index"

    # 4. TRACE: build graph & trace forward
    gb = client.post("/v1/trace/graph/build", json={}, headers=headers)
    assert gb.status_code == 201
    nodes = client.get("/v1/trace/graph/nodes?entity_type=account", headers=headers).json()
    assert len(nodes) >= 1
    fwd = client.post(
        "/v1/trace/forward",
        json={"entity_id": nodes[0]["id"], "max_hops": 2, "max_paths": 10},
        headers=headers,
    )
    assert fwd.status_code == 200
    assert fwd.json()["path_count"] >= 1

    # 5. ALERT: ingest & acknowledge
    alert = client.post("/v1/alerts/ingest/sentinel", json={"assessment_id": imm.json()["id"]}, headers=headers)
    assert alert.status_code == 201
    alert_id = alert.json()["id"]
    assert client.post(f"/v1/alerts/{alert_id}/acknowledge", headers=headers).status_code == 200

    # 6. RESPONSE: create case, upload evidence, verify integrity, generate report
    case = client.post(
        "/v1/cases",
        json={
            "title": "M19 Pilot Mule Investigation",
            "description": "End-to-end 7-module synthetic validation",
            "category": "mule_account",
            "severity": "HIGH",
            "alert_ids": [alert_id],
        },
        headers=headers,
    )
    assert case.status_code == 201
    case_id = case.json()["id"]

    ev = client.post(
        f"/v1/cases/{case_id}/evidence/upload",
        data={
            "title": "Synthetic Statement",
            "category": "bank_statement",
            "description": "Synthetic M19 statement",
        },
        files={"file": ("pilot_note.txt", b"Synthetic M19 pilot evidence payload.", "text/plain")},
        headers=headers,
    )
    assert ev.status_code == 201
    ev_id = ev.json()["id"]
    dl_ev = client.get(f"/v1/cases/{case_id}/evidence/{ev_id}/download", headers=headers)
    assert dl_ev.status_code == 200
    assert dl_ev.content == b"Synthetic M19 pilot evidence payload."

    rep = client.get(f"/v1/cases/{case_id}/report", headers=headers)
    assert rep.status_code == 200

    # 7. INTEL: multi-provider query, create indicator, evidence-backed verify & link to case
    mp = client.post(
        "/v1/intel/providers/query",
        json={"indicator_type": "domain", "indicator_value": "pay-verify-synth.example"},
        headers=headers,
    )
    assert mp.status_code == 200
    ind = client.post(
        "/v1/intel/indicators",
        json={
            "indicator_type": "counterparty",
            "indicator_value": "mule_hub_m19@upi",
            "source_name": "m19_pilot",
            "linked_case_id": case_id,
        },
        headers=headers,
    ).json()
    ver_ind = client.post(
        f"/v1/intel/indicators/{ind['id']}/lifecycle",
        json={
            "new_status": "VERIFIED",
            "reason": "Corroborated with M19 case evidence",
            "basis": "evidence_backed_review",
            "supporting_evidence_ids": [ev_id],
        },
        headers=headers,
    )
    assert ver_ind.status_code == 200
    assert ver_ind.json()["verification_status"] == "VERIFIED"
