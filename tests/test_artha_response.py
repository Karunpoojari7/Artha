"""Comprehensive tests for ARTHA RESPONSE: cases, lifecycle, evidence vault, custody, findings, and report."""

import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditEvent, CaseEvidence, User
from app.modules.artha_response import evidence_store


def _reg_login(client: TestClient, email: str) -> dict[str, str]:
    client.post("/v1/auth/register", json={"email": email, "password": "StrongPassword!123"})
    tok = client.post(
        "/v1/auth/login", json={"identifier": email, "password": "StrongPassword!123"}
    ).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def test_case_lifecycle_evidence_custody_findings_and_report(
    client: TestClient, test_engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(evidence_store, "EVIDENCE_STORAGE_ROOT", tmp_path / "evidence_vault")

    headers_a = _reg_login(client, "resp_a@example.test")
    headers_b = _reg_login(client, "resp_b@example.test")
    headers_an = _reg_login(client, "resp_an@example.test")

    with Session(test_engine) as session:
        an = session.scalar(select(User).where(User.email == "resp_an@example.test"))
        ua = session.scalar(select(User).where(User.email == "resp_a@example.test"))
        assert an and ua
        an.role = "analyst"
        an_id = str(an.id)
        ua_id = str(ua.id)
        session.commit()

    # Setup CONNECT -> SENTINEL -> ALERT for User A and User B
    def _make_alert(headers: dict[str, str], cp: str) -> tuple[str, str]:
        conn = client.post("/v1/connections", headers=headers, json={"provider_id": "csv_statement"}).json()
        con = client.post(
            "/v1/consents",
            headers=headers,
            json={
                "provider_id": "csv_statement",
                "connection_id": conn["id"],
                "purpose": "Response",
                "scope": {"transactions": "ingest"},
            },
        ).json()
        csv_data = (
            "date,amount,direction,channel,counterparty,transaction_id\n"
            f"2026-12-23T08:00:00+05:30,60000.00,debit,UPI,{cp},RSP_{cp}\n"
        ).encode()
        client.post(
            "/v1/transactions/import",
            headers=headers,
            data={"connection_id": conn["id"], "consent_id": con["id"], "commit": "true"},
            files={"file": ("rsp.csv", csv_data, "text/csv")},
        )
        tx_id = client.get("/v1/transactions", headers=headers).json()["items"][0]["id"]
        assess = client.post("/v1/risk/assess", headers=headers, json={"transaction_id": tx_id}).json()
        al = client.post(
            "/v1/alerts/ingest/sentinel", headers=headers, json={"assessment_id": assess["id"]}
        ).json()
        return tx_id, al["id"]

    tx_a, al_a = _make_alert(headers_a, "cp_a")
    tx_b, al_b = _make_alert(headers_b, "cp_b")

    # 1. Cross-user alert mixing rejected (403)
    assert (
        client.post(
            "/v1/cases",
            headers=headers_an,
            json={
                "title": "Cross user case",
                "description": "Should be rejected",
                "alert_ids": [al_a, al_b],
            },
        ).status_code
        == 403
    )

    # 2. Create case from User A's alert
    case = client.post(
        "/v1/cases",
        headers=headers_a,
        json={
            "title": "Unfamiliar high-value UPI transfer",
            "description": "Customer reported unfamiliar debit.",
            "alert_ids": [al_a],
            "bank_complaint_ref": "BANK-REF-2026-001",
        },
    ).json()
    case_id = case["id"]
    assert case["status"] == "OPEN"

    # Duplicate alert link rejected (409); cross-user alert link rejected (403)
    assert (
        client.post(f"/v1/cases/{case_id}/alerts", headers=headers_a, json={"alert_id": al_a}).status_code
        == 409
    )
    assert (
        client.post(f"/v1/cases/{case_id}/alerts", headers=headers_an, json={"alert_id": al_b}).status_code
        == 403
    )

    # User B cannot access User A's case
    assert client.get(f"/v1/cases/{case_id}", headers=headers_b).status_code == 403

    # 3. Assign case (rejects customer, accepts analyst)
    assert (
        client.post(
            f"/v1/cases/{case_id}/assign",
            headers=headers_an,
            json={"investigator_id": ua_id},
        ).status_code
        == 400
    )
    assigned = client.post(
        f"/v1/cases/{case_id}/assign",
        headers=headers_an,
        json={"investigator_id": an_id, "reason": "Assigned for triage"},
    ).json()
    assert assigned["status"] == "ASSIGNED"

    # 4. Upload evidence: reject executable/fake PNG, accept valid PNG
    assert (
        client.post(
            f"/v1/cases/{case_id}/evidence/upload",
            headers=headers_a,
            data={"category": "document", "title": "Bad EXE", "description": "Executable"},
            files={"file": ("malware.exe", b"MZ\x90\x00", "application/octet-stream")},
        ).status_code
        == 400
    )
    assert (
        client.post(
            f"/v1/cases/{case_id}/evidence/upload",
            headers=headers_a,
            data={"category": "screenshot", "title": "Fake PNG", "description": "Spoofed"},
            files={"file": ("fake.png", b"NOT_A_PNG", "image/png")},
        ).status_code
        == 400
    )

    valid_png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
    ev_up = client.post(
        f"/v1/cases/{case_id}/evidence/upload",
        headers=headers_a,
        data={
            "category": "screenshot",
            "title": "UPI receipt screenshot",
            "description": "Redacted payment screenshot",
        },
        files={"file": ("receipt.png", valid_png, "image/png")},
    )
    assert ev_up.status_code == 201
    ev_id = ev_up.json()["id"]
    assert len(ev_up.json()["sha256_hash"]) == 64

    # Download & verify SHA-256 + safe headers
    dl = client.get(f"/v1/cases/{case_id}/evidence/{ev_id}/download", headers=headers_a)
    assert dl.status_code == 200
    assert dl.content == valid_png
    assert dl.headers["X-Content-Type-Options"] == "nosniff"
    assert "attachment" in dl.headers["Content-Disposition"]

    # Reference evidence: cross-user transaction rejected (403), own transaction accepted (201)
    assert (
        client.post(
            f"/v1/cases/{case_id}/evidence/reference",
            headers=headers_an,
            json={
                "category": "transaction",
                "title": "Cross-user txn",
                "description": "Should fail",
                "source_module": "ARTHA_CONNECT",
                "source_ref_id": tx_b,
            },
        ).status_code
        == 403
    )
    ev_ref = client.post(
        f"/v1/cases/{case_id}/evidence/reference",
        headers=headers_a,
        json={
            "category": "transaction",
            "title": "Disputed UPI debit",
            "description": "CONNECT transaction record",
            "source_module": "ARTHA_CONNECT",
            "source_ref_id": tx_a,
        },
    )
    assert ev_ref.status_code == 201

    # Chain of custody events are append-only (no DELETE)
    client.post(
        f"/v1/cases/{case_id}/evidence/{ev_id}/custody",
        headers=headers_an,
        json={"event_type": "legal_hold", "reason": "Preserving for bank dispute"},
    )
    custody = client.get(f"/v1/cases/{case_id}/evidence/{ev_id}/custody", headers=headers_a).json()
    assert [c["event_type"] for c in custody] == [
        "collected",
        "registered",
        "integrity_verified",
        "accessed",
        "legal_hold",
    ]
    assert client.delete(f"/v1/cases/{case_id}/evidence/{ev_id}/custody", headers=headers_an).status_code == 405

    # 5. Workspace notes (internal hidden from customer) & findings (require valid evidence)
    client.post(
        f"/v1/cases/{case_id}/notes",
        headers=headers_an,
        json={"note_type": "observation", "is_internal": True, "body": "Internal analyst note"},
    )
    client.post(
        f"/v1/cases/{case_id}/notes",
        headers=headers_an,
        json={"note_type": "question", "is_internal": False, "body": "Please share bank SRN"},
    )
    assert len(client.get(f"/v1/cases/{case_id}/notes", headers=headers_a).json()) == 1
    assert len(client.get(f"/v1/cases/{case_id}/notes", headers=headers_an).json()) == 2

    # Finding without case evidence rejected (422)
    assert (
        client.post(
            f"/v1/cases/{case_id}/findings",
            headers=headers_an,
            json={
                "title": "Unsupported finding",
                "description": "Missing evidence ref",
                "category": "unfamiliar_transfer",
                "evidential_strength": "preliminary",
                "supporting_evidence_ids": [str(uuid.uuid4())],
            },
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/v1/cases/{case_id}/findings",
            headers=headers_an,
            json={
                "title": "High-value debit corroborated by screenshot",
                "description": "Transaction aligns with customer report.",
                "category": "unfamiliar_transfer",
                "evidential_strength": "moderate",
                "supporting_evidence_ids": [ev_id, ev_ref.json()["id"]],
                "transaction_refs": [tx_a],
            },
        ).status_code
        == 201
    )

    # 6. Case lifecycle transitions & closure conclusion requirement
    client.post(
        f"/v1/cases/{case_id}/status",
        headers=headers_an,
        json={"to_status": "IN_PROGRESS", "reason": "Reviewing evidence"},
    )
    client.post(
        f"/v1/cases/{case_id}/status",
        headers=headers_an,
        json={"to_status": "PENDING_REVIEW", "reason": "Ready for supervisor sign-off"},
    )
    # Closing without conclusion rejected (422)
    assert (
        client.post(
            f"/v1/cases/{case_id}/status",
            headers=headers_an,
            json={"to_status": "CLOSED", "reason": "Closing"},
        ).status_code
        == 422
    )
    closed = client.post(
        f"/v1/cases/{case_id}/status",
        headers=headers_an,
        json={
            "to_status": "CLOSED",
            "reason": "Investigation completed",
            "conclusion_category": "suspicious_activity_identified",
            "conclusion_summary": "Customer advised to file bank dispute and 1930 report.",
        },
    ).json()
    assert closed["status"] == "CLOSED"
    assert closed["closed_at"] is not None

    # 7. Generate report & verify 1930 guidance + custody completeness
    report = client.get(f"/v1/cases/{case_id}/report", headers=headers_a).json()
    assert report["custody_chain_complete"] is True
    assert report["official_reporting_guidance"]["national_helpline"] == "1930"
    assert len(report["findings"]) == 1

    # 8. Simulate evidence tampering on disk -> download fails (409) & report flags corruption
    with Session(test_engine) as session:
        ev_rec = session.get(CaseEvidence, uuid.UUID(ev_id))
        assert ev_rec and ev_rec.stored_filename
        tamper_path = tmp_path / "evidence_vault" / case_id / ev_rec.stored_filename
        tamper_path.write_bytes(b"CORRUPTED_BYTES")

    assert (
        client.get(f"/v1/cases/{case_id}/evidence/{ev_id}/download", headers=headers_a).status_code
        == 409
    )
    report_after = client.get(f"/v1/cases/{case_id}/report", headers=headers_a).json()
    assert report_after["custody_chain_complete"] is False

    with Session(test_engine) as session:
        actions = session.scalars(select(AuditEvent.action)).all()
        assert "response.case_created" in actions
        assert "response.evidence_uploaded" in actions
        assert "response.report_generated" in actions
