"""End-to-end platform integration and cross-module security tests for ARTHA."""

import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditEvent, User
from app.modules.artha_response import evidence_store

_DATASET_PATH = (
    Path(__file__).resolve().parents[2] / "datasets" / "synthetic" / "artha_e2e_scenario.csv"
)


def _reg_login(
    client: TestClient, email: str, extra_headers: dict[str, str] | None = None
) -> dict[str, str]:
    hdrs = extra_headers or {}
    client.post(
        "/v1/auth/register",
        json={"email": email, "password": "StrongPassword!123"},
        headers=hdrs,
    )
    tok = client.post(
        "/v1/auth/login",
        json={"identifier": email, "password": "StrongPassword!123"},
        headers=hdrs,
    ).json()["access_token"]
    return {"Authorization": f"Bearer {tok}", **hdrs}


def test_complete_end_to_end_investigation_workflow_and_traceability(
    client: TestClient, test_engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify User -> Connection -> Consent -> Transaction -> Assessment -> Trace -> Alert -> Case -> Evidence -> Report."""
    monkeypatch.setattr(evidence_store, "EVIDENCE_STORAGE_ROOT", tmp_path / "e2e_vault")
    corr_header = {"X-Correlation-ID": "corr_e2e_workflow_001"}

    # Step 1: Identity & RBAC (GUARD)
    headers_cust = _reg_login(client, "e2e_cust@example.test", corr_header)
    headers_an = _reg_login(client, "e2e_analyst@example.test", corr_header)
    with Session(test_engine) as session:
        an = session.scalar(select(User).where(User.email == "e2e_analyst@example.test"))
        assert an is not None
        an.role = "analyst"
        an_id = str(an.id)
        session.commit()

    # Train baseline ML model as analyst
    assert (
        client.post(
            "/v1/risk/models/train-baseline",
            headers=headers_an,
            json={"model_version": "iforest-e2e-0.1", "random_seed": 42, "sample_count": 60},
        ).status_code
        == 201
    )

    # Step 2: Connection, Consent & CSV Statement Ingestion (CONNECT)
    conn = client.post(
        "/v1/connections",
        headers=headers_cust,
        json={"provider_id": "csv_statement", "display_name": "E2E Synthetic Bank"},
    ).json()
    consent = client.post(
        "/v1/consents",
        headers=headers_cust,
        json={
            "provider_id": "csv_statement",
            "connection_id": conn["id"],
            "purpose": "E2E fraud intelligence verification",
            "scope": {"transactions": "ingest"},
        },
    ).json()

    csv_bytes = _DATASET_PATH.read_bytes()
    imp = client.post(
        "/v1/transactions/import",
        headers=headers_cust,
        data={"connection_id": conn["id"], "consent_id": consent["id"], "commit": "true"},
        files={"file": ("artha_e2e_scenario.csv", csv_bytes, "text/csv")},
    )
    assert imp.status_code == 200
    assert imp.json()["batch"]["imported_count"] == 8

    # Duplicate CSV upload is deduplicated cleanly
    imp_dup = client.post(
        "/v1/transactions/import",
        headers=headers_cust,
        data={"connection_id": conn["id"], "consent_id": consent["id"], "commit": "true"},
        files={"file": ("artha_e2e_scenario.csv", csv_bytes, "text/csv")},
    ).json()
    assert imp_dup["batch"]["imported_count"] == 0
    assert imp_dup["batch"]["duplicate_count"] == 8

    txns = client.get("/v1/transactions", headers=headers_cust).json()["items"]
    tx_suspect = next(t for t in txns if t["provider_transaction_id"] == "E2E_TX_007")
    assert tx_suspect["amount_minor"] == 7_500_000  # ₹75,000.00 in paise

    # Step 3: Risk Assessment (SENTINEL)
    assess = client.post(
        "/v1/risk/assess",
        headers=headers_cust,
        json={"transaction_id": tx_suspect["id"]},
    ).json()
    assert assess["score_type"] == "heuristic_index"
    assert assess["detection_method"] == "hybrid_rules_iforest"
    assert assess["model_version"] == "iforest-e2e-0.1"
    assert "advisory only" in assess["explanation"].lower()
    rule_ids = {f["rule_id"] for f in assess["findings"]}
    assert {"VAL-001", "VAL-002", "FM-001", "TIME-001"}.issubset(rule_ids)

    # Step 4: Relationship Graph & Money-Trail Tracing (TRACE)
    build = client.post("/v1/trace/graph/build", headers=headers_cust).json()
    assert build["transaction_count"] == 8
    cp_nodes = client.get(
        "/v1/trace/entities/search?q=suspect_mule_99", headers=headers_cust
    ).json()
    assert len(cp_nodes) == 1
    rels = client.get(
        f"/v1/trace/entities/{cp_nodes[0]['id']}/relationships", headers=headers_cust
    ).json()
    assert len(rels) == 1
    assert tx_suspect["id"] in rels[0]["supporting_transaction_ids"]

    # Step 5: Alert Generation & Correlation (ALERT)
    al_sent = client.post(
        "/v1/alerts/ingest/sentinel",
        headers=headers_cust,
        json={"assessment_id": assess["id"]},
    ).json()
    # Correlate TRACE relationship sharing E2E_TX_007 into the same open alert
    al_trace = client.post(
        "/v1/alerts/ingest/trace",
        headers=headers_cust,
        json={"relationship_id": rels[0]["id"]},
    ).json()
    assert al_trace["id"] == al_sent["id"]

    # Duplicate ingestion returns the same alert
    al_dup = client.post(
        "/v1/alerts/ingest/sentinel",
        headers=headers_cust,
        json={"assessment_id": assess["id"]},
    ).json()
    assert al_dup["id"] == al_sent["id"]

    # Step 6: Investigation Case, Evidence, Custody & Report (RESPONSE)
    case = client.post(
        "/v1/cases",
        headers=headers_cust,
        json={
            "title": "E2E Unfamiliar Late-Night UPI Transfer",
            "description": "Investigating ₹75,000 rapid debit after unexpected IMPS credit.",
            "alert_ids": [al_sent["id"]],
            "bank_complaint_ref": "E2E-BANK-REF-001",
        },
    ).json()
    case_id = case["id"]

    client.post(
        f"/v1/cases/{case_id}/assign",
        headers=headers_an,
        json={"investigator_id": an_id, "reason": "E2E analyst assignment"},
    )
    ev_txn = client.post(
        f"/v1/cases/{case_id}/evidence/reference",
        headers=headers_an,
        json={
            "category": "transaction",
            "title": "Suspect UPI Debit E2E_TX_007",
            "description": "Primary disputed transaction",
            "source_module": "ARTHA_CONNECT",
            "source_ref_id": tx_suspect["id"],
        },
    ).json()
    valid_png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
    ev_img = client.post(
        f"/v1/cases/{case_id}/evidence/upload",
        headers=headers_cust,
        data={
            "category": "screenshot",
            "title": "Customer app alert screenshot",
            "description": "Synthetic screenshot",
        },
        files={"file": ("e2e_alert.png", valid_png, "image/png")},
    ).json()

    client.post(
        f"/v1/cases/{case_id}/findings",
        headers=headers_an,
        json={
            "title": "Rapid pass-through pattern observed",
            "description": "₹85,000 IMPS credit followed within 8m by ₹75,000 UPI debit.",
            "category": "pass_through_lead",
            "evidential_strength": "strong",
            "supporting_evidence_ids": [ev_txn["id"], ev_img["id"]],
            "transaction_refs": [tx_suspect["id"]],
        },
    )
    client.post(
        f"/v1/cases/{case_id}/status",
        headers=headers_an,
        json={"to_status": "IN_PROGRESS", "reason": "Reviewing evidence"},
    )
    client.post(
        f"/v1/cases/{case_id}/status",
        headers=headers_an,
        json={"to_status": "PENDING_REVIEW", "reason": "Ready for closure"},
    )
    client.post(
        f"/v1/cases/{case_id}/status",
        headers=headers_an,
        json={
            "to_status": "CLOSED",
            "reason": "E2E investigation completed",
            "conclusion_category": "suspicious_activity_identified",
            "conclusion_summary": "Customer guided to bank channel and 1930 helpline.",
        },
    )

    report = client.get(f"/v1/cases/{case_id}/report", headers=headers_cust).json()
    assert report["custody_chain_complete"] is True
    assert report["official_reporting_guidance"]["national_helpline"] == "1930"
    assert len(report["evidence_summary"]) == 2
    assert len(report["findings"]) == 1

    # Step 7: Complete Auditability & Correlation ID Propagation
    with Session(test_engine) as session:
        events = session.scalars(
            select(AuditEvent).where(AuditEvent.correlation_id == "corr_e2e_workflow_001")
        ).all()
        actions = {e.action for e in events}
        assert {
            "auth.register",
            "auth.login_success",
            "connection.created",
            "consent.created",
            "import.csv_completed",
            "sentinel.model_trained",
            "sentinel.risk_assessed",
            "trace.graph_built",
            "alert.sentinel_ingested",
            "alert.trace_ingested",
            "response.case_created",
            "response.evidence_uploaded",
            "response.finding_recorded",
            "response.case_status_changed",
            "response.report_generated",
        }.issubset(actions)


def test_cross_module_security_boundaries_end_to_end(
    client: TestClient, test_engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify cross-user, RBAC, revoked consent, disconnected source, and tampering boundaries."""
    monkeypatch.setattr(evidence_store, "EVIDENCE_STORAGE_ROOT", tmp_path / "sec_vault")
    headers_a = _reg_login(client, "xmod_a@example.test")
    headers_b = _reg_login(client, "xmod_b@example.test")

    conn_b = client.post(
        "/v1/connections", headers=headers_b, json={"provider_id": "csv_statement"}
    ).json()
    con_b = client.post(
        "/v1/consents",
        headers=headers_b,
        json={
            "provider_id": "csv_statement",
            "connection_id": conn_b["id"],
            "purpose": "XMod",
            "scope": {"transactions": "ingest"},
        },
    ).json()
    client.post(
        "/v1/transactions/import",
        headers=headers_b,
        data={"connection_id": conn_b["id"], "consent_id": con_b["id"], "commit": "true"},
        files={"file": ("b.csv", _DATASET_PATH.read_bytes(), "text/csv")},
    )
    tx_b = client.get("/v1/transactions", headers=headers_b).json()["items"][0]["id"]
    ass_b = client.post(
        "/v1/risk/assess", headers=headers_b, json={"transaction_id": tx_b}
    ).json()["id"]
    client.post("/v1/trace/graph/build", headers=headers_b)
    al_b = client.post(
        "/v1/alerts/ingest/sentinel", headers=headers_b, json={"assessment_id": ass_b}
    ).json()["id"]
    case_b = client.post(
        "/v1/cases",
        headers=headers_b,
        json={"title": "User B Case", "description": "Private", "alert_ids": [al_b]},
    ).json()["id"]

    # User A cannot access any of User B's resources across all 5 downstream modules
    assert client.get(f"/v1/transactions/{tx_b}", headers=headers_a).status_code == 403
    assert client.get(f"/v1/risk/assessments/{ass_b}", headers=headers_a).status_code == 403
    assert (
        client.get(f"/v1/trace/evidence/{tx_b}", headers=headers_a).status_code == 403
    )
    assert client.get(f"/v1/alerts/{al_b}", headers=headers_a).status_code == 403
    assert client.get(f"/v1/cases/{case_b}", headers=headers_a).status_code == 403

    # Customer (User A) cannot invoke privileged operations
    assert (
        client.post(
            "/v1/risk/models/train-baseline",
            headers=headers_a,
            json={"model_version": "iforest-unauth", "random_seed": 1, "sample_count": 30},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/v1/alerts/{al_b}/escalate",
            headers=headers_a,
            json={"reason": "Unauthorized escalation"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/v1/cases/{case_b}/evidence/{uuid.uuid4()}/custody",
            headers=headers_a,
            json={"event_type": "legal_hold", "reason": "Unauthorized custody"},
        ).status_code
        == 403
    )

    # Revoked consent blocks ingestion
    client.post(f"/v1/consents/{con_b['id']}/revoke", headers=headers_b)
    assert (
        client.post(
            "/v1/transactions/import",
            headers=headers_b,
            data={"connection_id": conn_b["id"], "consent_id": con_b["id"], "commit": "true"},
            files={"file": ("b2.csv", _DATASET_PATH.read_bytes(), "text/csv")},
        ).status_code
        == 403
    )

    # Disconnecting connection removes its data from TRACE rebuild
    client.delete(f"/v1/connections/{conn_b['id']}", headers=headers_b)
    rebuilt = client.post("/v1/trace/graph/build", headers=headers_b).json()
    assert rebuilt["transaction_count"] == 0
