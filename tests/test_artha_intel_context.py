"""Milestone 14 tests for ARTHA INTEL indicators, provenance, SSRF safety, lifecycle, and integrations."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditEvent, BankAccount, Transaction, User


def _auth(client: TestClient, test_engine, *, email: str, role: str = "customer") -> dict[str, str]:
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


def test_intel_indicators_ssrf_lifecycle_and_isolation(client: TestClient, test_engine) -> None:
    cust_a = _auth(client, test_engine, email="intel_a@artha.local", role="customer")
    cust_b = _auth(client, test_engine, email="intel_b@artha.local", role="customer")
    analyst = _auth(client, test_engine, email="intel_analyst@artha.local", role="analyst")

    # SSRF, URL schemes, private IP, and unsafe domain blocking
    for bad_payload in (
        {"indicator_type": "domain", "indicator_value": "https://evil.example/steal", "source_name": "test"},
        {"indicator_type": "domain", "indicator_value": "localhost.local", "source_name": "test"},
        {"indicator_type": "ip_address", "indicator_value": "127.0.0.1", "source_name": "test"},
        {"indicator_type": "ip_address", "indicator_value": "192.168.1.10", "source_name": "test"},
        {"indicator_type": "ip_address", "indicator_value": "169.254.169.254", "source_name": "test"},
    ):
        resp = client.post("/v1/intel/indicators", json=bad_payload, headers=cust_a)
        assert resp.status_code == 422

    # Simulated external provider failure returns safe 503
    fail_resp = client.post(
        "/v1/intel/providers/lookup",
        json={"indicator_type": "domain", "indicator_value": "fail-provider.example"},
        headers=analyst,
    )
    assert fail_resp.status_code == 503

    # Deterministic synthetic infra lookup
    ok_lookup = client.post(
        "/v1/intel/providers/lookup",
        json={"indicator_type": "domain", "indicator_value": "pay-verify-synth.example"},
        headers=analyst,
    )
    assert ok_lookup.status_code == 200
    assert ok_lookup.json()["attributes"]["resolved_ip"] == "198.51.100.42"

    # Indicator creation with sensitive identifier masking & duplicate detection
    ind_acct = client.post(
        "/v1/intel/indicators",
        json={
            "indicator_type": "bank_account",
            "indicator_value": "9988776655443322",
            "source_name": "synthetic_report",
            "epistemic_class": "unverified_intel",
        },
        headers=cust_a,
    )
    assert ind_acct.status_code == 201
    assert ind_acct.json()["protected_value"] == "****3322"
    assert ind_acct.json()["verification_status"] == "NEW"

    dup = client.post(
        "/v1/intel/indicators",
        json={
            "indicator_type": "bank_account",
            "indicator_value": "9988776655443322",
            "source_name": "synthetic_report",
        },
        headers=cust_a,
    )
    assert dup.status_code == 409

    # Cross-user isolation: cust_b cannot view or transition cust_a's indicator
    ind_id = ind_acct.json()["id"]
    assert client.get(f"/v1/intel/indicators/{ind_id}", headers=cust_b).status_code == 403

    # Customer cannot verify/reject/expire indicator (403)
    assert (
        client.post(
            f"/v1/intel/indicators/{ind_id}/lifecycle",
            json={"new_status": "VERIFIED"},
            headers=cust_a,
        ).status_code
        == 403
    )

    # Analyst lifecycle: NEW -> UNDER_REVIEW -> VERIFIED -> EXPIRED
    assert (
        client.post(
            f"/v1/intel/indicators/{ind_id}/lifecycle",
            json={"new_status": "UNDER_REVIEW", "notes": "Reviewing provenance"},
            headers=analyst,
        ).status_code
        == 200
    )
    ver = client.post(
        f"/v1/intel/indicators/{ind_id}/lifecycle",
        json={
            "new_status": "VERIFIED",
            "reason": "Corroborated against synthetic case records",
            "basis": "analyst_corroboration",
        },
        headers=analyst,
    )
    assert ver.status_code == 200
    assert ver.json()["verification_status"] == "VERIFIED"
    assert ver.json()["epistemic_class"] == "analyst_confirmed"

    exp = client.post(
        f"/v1/intel/indicators/{ind_id}/lifecycle",
        json={
            "new_status": "EXPIRED",
            "reason": "Indicator TTL elapsed during review",
            "basis": "ttl_expired",
        },
        headers=analyst,
    )
    assert exp.status_code == 200
    assert exp.json()["verification_status"] == "EXPIRED"

    # Search filter
    found = client.get("/v1/intel/indicators?q=3322&verification_status=EXPIRED", headers=analyst)
    assert found.status_code == 200
    assert found.json()["total"] >= 1


def test_intel_integrations_sentinel_trace_alert_response(client: TestClient, test_engine) -> None:
    analyst = _auth(client, test_engine, email="intel_int@artha.local", role="analyst")
    other_cust = _auth(client, test_engine, email="intel_other@artha.local", role="customer")

    conn = client.post("/v1/connections", json={"provider_id": "demo_synthetic"}, headers=analyst).json()
    with Session(test_engine) as db:
        acct = BankAccount(
            connection_id=uuid.UUID(conn["id"]),
            institution_id="SYNTH_BANK",
            account_token="INTEL-ACCT-1",
            currency="INR",
        )
        db.add(acct)
        db.flush()
        tx = Transaction(
            account_id=acct.id,
            provider_transaction_id="INTEL-TX-1",
            source="demo_synthetic",
            fingerprint=f"fp-int-{uuid.uuid4().hex[:8]}",
            occurred_at=datetime.now(UTC) - timedelta(minutes=5),
            amount_minor=5_500_000,
            currency="INR",
            direction="debit",
            transaction_type="IMPS",
            counterparty="suspect_domain_cp@upi",
            description="High-value transfer",
        )
        db.add(tx)
        db.commit()
        tx_id = tx.id

    # SENTINEL assessment + ALERT creation
    assess = client.post("/v1/risk/assess", json={"transaction_id": str(tx_id)}, headers=analyst).json()
    alert = client.post("/v1/alerts/ingest/sentinel", json={"assessment_id": assess["id"]}, headers=analyst).json()

    # RESPONSE case creation
    case = client.post(
        "/v1/cases",
        json={
            "title": "INTEL Integration Case",
            "description": "Case for intelligence enrichment",
            "category": "fraud",
            "severity": "HIGH",
            "alert_ids": [alert["id"]],
        },
        headers=analyst,
    ).json()

    # Create counterparty, domain, IP indicators & contextual TRACE relationships
    ind_cp = client.post(
        "/v1/intel/indicators",
        json={
            "indicator_type": "counterparty",
            "indicator_value": "suspect_domain_cp@upi",
            "source_name": "alert_enrichment",
            "linked_alert_id": alert["id"],
        },
        headers=analyst,
    ).json()
    ind_dom = client.post(
        "/v1/intel/indicators",
        json={
            "indicator_type": "domain",
            "indicator_value": "pay-verify-synth.example",
            "source_name": "synthetic_infra_v1",
            "epistemic_class": "derived_indicator",
        },
        headers=analyst,
    ).json()
    rel = client.post(
        "/v1/intel/relationships",
        json={
            "source_indicator_id": ind_cp["id"],
            "target_indicator_id": ind_dom["id"],
            "relationship_type": "COUNTERPARTY_TO_DOMAIN",
            "classification": "inferred",
            "source_name": "synthetic_infra_v1",
            "provenance_ref": "lookup:pay-verify-synth.example",
        },
        headers=analyst,
    )
    assert rel.status_code == 201

    # SENTINEL context leaves score unmodified
    s_ctx = client.get(f"/v1/intel/sentinel/{assess['id']}/context", headers=analyst)
    assert s_ctx.status_code == 200
    assert s_ctx.json()["rule_output"]["score_modified_by_intel"] is False
    assert len(s_ctx.json()["intelligence_context"]) == 1

    # TRACE contextual relationships include explicit caveat
    t_ctx = client.get("/v1/intel/trace/context", headers=analyst)
    assert t_ctx.status_code == 200
    assert t_ctx.json()["relationship_category"] == "contextual_intelligence"
    assert len(t_ctx.json()["items"]) >= 1

    # ALERT context enrichment & analyst acknowledgement without auto-escalation
    a_ctx = client.get(f"/v1/intel/alerts/{alert['id']}/context", headers=analyst)
    assert a_ctx.status_code == 200
    assert a_ctx.json()["auto_escalation_performed"] is False
    assert len(a_ctx.json()["linked_indicators"]) == 1
    ack = client.post(
        f"/v1/intel/alerts/{alert['id']}/acknowledge-context",
        json={"notes": "Context reviewed; keeping alert state"},
        headers=analyst,
    )
    assert ack.status_code == 200

    # RESPONSE case linkage & cross-user case permission check
    link = client.post(
        f"/v1/intel/indicators/{ind_cp['id']}/link-case",
        json={"case_id": case["id"], "notes": "Attached to investigation case"},
        headers=analyst,
    )
    assert link.status_code == 200
    assert link.json()["linked_case_id"] == case["id"]
    assert client.get(f"/v1/intel/cases/{case['id']}/indicators", headers=other_cust).status_code == 403
    assert client.get(f"/v1/intel/cases/{case['id']}/indicators", headers=analyst).json()["total"] == 1

    with Session(test_engine) as db:
        audits = list(db.scalars(select(AuditEvent).where(AuditEvent.action.like("intel.%"))).all())
        assert len(audits) >= 4
