"""Comprehensive tests for ARTHA ALERT: correlation, lifecycle, assignment, escalation, notifications, and dashboard."""

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models import Alert, AuditEvent, User
from app.modules.artha_alert import service as alert_service
from app.modules.artha_alert.engine import compute_operational_priority, is_valid_transition


def _reg_login(client: TestClient, email: str) -> dict[str, str]:
    client.post("/v1/auth/register", json={"email": email, "password": "StrongPassword!123"})
    tok = client.post(
        "/v1/auth/login", json={"identifier": email, "password": "StrongPassword!123"}
    ).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def test_priority_calculation_and_lifecycle_state_machine() -> None:
    p1_score, p1_lvl = compute_operational_priority(
        "CRITICAL", finding_count=3, exposure_minor=15_000_000, age_hours=12
    )
    assert p1_lvl == "P1"
    assert p1_score >= Decimal("80.00")

    assert is_valid_transition("NEW", "ACKNOWLEDGED") is True
    assert is_valid_transition("NEW", "RESOLVED") is False
    assert is_valid_transition("RESOLVED", "IN_REVIEW") is True


def test_alert_generation_correlation_dedup_lifecycle_and_collaboration(
    client: TestClient, test_engine
) -> None:
    headers_a = _reg_login(client, "al_a@example.test")
    headers_b = _reg_login(client, "al_b@example.test")
    headers_an = _reg_login(client, "al_analyst@example.test")
    headers_adm = _reg_login(client, "al_admin@example.test")

    with Session(test_engine) as session:
        an = session.scalar(select(User).where(User.email == "al_analyst@example.test"))
        adm = session.scalar(select(User).where(User.email == "al_admin@example.test"))
        user_a = session.scalar(select(User).where(User.email == "al_a@example.test"))
        assert an and adm and user_a
        an.role = "analyst"
        adm.role = "admin"
        an_id = str(an.id)
        user_a_id = str(user_a.id)
        session.commit()

    # Setup CONNECT + SENTINEL + TRACE for User A
    conn = client.post("/v1/connections", headers=headers_a, json={"provider_id": "csv_statement"}).json()
    consent = client.post(
        "/v1/consents",
        headers=headers_a,
        json={
            "provider_id": "csv_statement",
            "connection_id": conn["id"],
            "purpose": "Alert test",
            "scope": {"transactions": "ingest"},
        },
    ).json()
    csv_data = (
        b"date,amount,direction,channel,counterparty,transaction_id\n"
        b"2026-12-23T08:00:00+05:30,60000.00,debit,UPI,suspect@okaxis,AL_TX_1\n"
        b"2026-12-23T09:00:00+05:30,500.00,debit,UPI,normal@okaxis,AL_TX_2\n"
    )
    client.post(
        "/v1/transactions/import",
        headers=headers_a,
        data={"connection_id": conn["id"], "consent_id": consent["id"], "commit": "true"},
        files={"file": ("al.csv", csv_data, "text/csv")},
    )
    txns = client.get("/v1/transactions", headers=headers_a).json()["items"]
    tx1 = next(t for t in txns if t["provider_transaction_id"] == "AL_TX_1")
    tx2 = next(t for t in txns if t["provider_transaction_id"] == "AL_TX_2")

    a1 = client.post("/v1/risk/assess", headers=headers_a, json={"transaction_id": tx1["id"]}).json()
    a2 = client.post("/v1/risk/assess", headers=headers_a, json={"transaction_id": tx2["id"]}).json()
    client.post("/v1/trace/graph/build", headers=headers_a)
    rels = client.get("/v1/trace/graph/edges", headers=headers_a).json()
    rel_tx1 = next(r for r in rels if tx1["id"] in r["supporting_transaction_ids"])

    # 1. Ingest SENTINEL alert for tx1
    al1 = client.post(
        "/v1/alerts/ingest/sentinel", headers=headers_a, json={"assessment_id": a1["id"]}
    )
    assert al1.status_code == 201
    alert_id = al1.json()["id"]

    # 2. Duplicate ingestion of same assessment returns same alert (no duplicate)
    al1_dup = client.post(
        "/v1/alerts/ingest/sentinel", headers=headers_a, json={"assessment_id": a1["id"]}
    )
    assert al1_dup.json()["id"] == alert_id

    # 3. Ingest TRACE relationship sharing tx1 -> correlates into same alert!
    al_tr = client.post(
        "/v1/alerts/ingest/trace", headers=headers_a, json={"relationship_id": rel_tx1["id"]}
    )
    assert al_tr.status_code == 201
    assert al_tr.json()["id"] == alert_id
    detail = client.get(f"/v1/alerts/{alert_id}", headers=headers_a).json()
    assert len(detail["source_references"]) == 2

    # 4. Unrelated tx2 creates a separate alert
    al2 = client.post(
        "/v1/alerts/ingest/sentinel", headers=headers_a, json={"assessment_id": a2["id"]}
    ).json()
    assert al2["id"] != alert_id

    # 5. Cross-user isolation: User B cannot access User A's alert or ingest User A's assessment
    assert client.get(f"/v1/alerts/{alert_id}", headers=headers_b).status_code == 403
    assert (
        client.post(
            "/v1/alerts/ingest/sentinel", headers=headers_b, json={"assessment_id": a1["id"]}
        ).status_code
        == 403
    )

    # 6. Lifecycle transitions: NEW -> RESOLVED directly rejected (409)
    assert (
        client.post(
            f"/v1/alerts/{alert_id}/resolve",
            headers=headers_an,
            json={"reason": "Cannot skip review"},
        ).status_code
        == 409
    )

    # Customer acknowledges own alert, analyst reviews, escalates, and resolves
    assert client.post(f"/v1/alerts/{alert_id}/acknowledge", headers=headers_a).status_code == 200
    assert (
        client.post(
            f"/v1/alerts/{alert_id}/status",
            headers=headers_an,
            json={"to_status": "IN_REVIEW", "reason": "Analyst starting review"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/v1/alerts/{alert_id}/escalate",
            headers=headers_an,
            json={"reason": "Requires specialist escalation review"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/v1/alerts/{alert_id}/resolve",
            headers=headers_an,
            json={"reason": "Customer verified transaction via support"},
        ).status_code
        == 200
    )

    # 7. Assignment: cannot assign to customer (400), analyst can assign to analyst (200)
    assert (
        client.post(
            f"/v1/alerts/{alert_id}/assign",
            headers=headers_an,
            json={"analyst_id": user_a_id},
        ).status_code
        == 400
    )
    assert (
        client.post(
            f"/v1/alerts/{alert_id}/assign",
            headers=headers_an,
            json={"analyst_id": an_id, "reason": "Assigning to primary analyst"},
        ).status_code
        == 200
    )

    # 8. Comments & internal note isolation
    assert (
        client.post(
            f"/v1/alerts/{alert_id}/comments",
            headers=headers_a,
            json={"body": "Customer note", "is_internal": True},
        ).status_code
        == 403
    )
    client.post(
        f"/v1/alerts/{alert_id}/comments",
        headers=headers_an,
        json={"body": "Internal analyst note", "is_internal": True},
    )
    client.post(
        f"/v1/alerts/{alert_id}/comments",
        headers=headers_an,
        json={"body": "Public update", "is_internal": False},
    )
    assert len(client.get(f"/v1/alerts/{alert_id}/comments", headers=headers_a).json()) == 1
    assert len(client.get(f"/v1/alerts/{alert_id}/comments", headers=headers_an).json()) == 2

    # 9. Notifications & bulk mark-read
    notifs_a = client.get("/v1/notifications", headers=headers_a).json()
    assert len(notifs_a) >= 2
    assert client.post(f"/v1/notifications/{notifs_a[0]['id']}/read", headers=headers_b).status_code == 403
    bulk = client.post(
        "/v1/notifications/read-bulk",
        headers=headers_a,
        json={"notification_ids": [n["id"] for n in notifs_a]},
    )
    assert bulk.status_code == 200
    assert bulk.json()["marked_read"] == len(notifs_a)

    # 10. Dashboard metrics & admin policy
    metrics = client.get("/v1/alerts/dashboard/metrics", headers=headers_an).json()
    assert metrics["total_alerts"] == 2
    assert metrics["assigned_alerts"] == 1
    assert len(client.get("/v1/alerts/dashboard/trends", headers=headers_an).json()) >= 1
    assert (
        client.put(
            "/v1/alerts/policies/POL-ESC-CRITICAL",
            headers=headers_adm,
            json={"config_json": {"auto_escalate": True}},
        ).status_code
        == 200
    )

    with Session(test_engine) as session:
        actions = session.scalars(select(AuditEvent.action)).all()
        assert "alert.sentinel_ingested" in actions
        assert "alert.trace_ingested" in actions
        assert "alert.status_changed" in actions


def test_alert_ingest_rollback_on_db_failure(
    client: TestClient, test_engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers = _reg_login(client, "al_rb@example.test")
    conn = client.post("/v1/connections", headers=headers, json={"provider_id": "csv_statement"}).json()
    consent = client.post(
        "/v1/consents",
        headers=headers,
        json={
            "provider_id": "csv_statement",
            "connection_id": conn["id"],
            "purpose": "Rollback",
            "scope": {"transactions": "ingest"},
        },
    ).json()
    csv_data = (
        b"date,amount,direction,channel,counterparty,transaction_id\n"
        b"2026-12-23T08:00:00+05:30,60000.00,debit,UPI,rb@okaxis,RB_TX_1\n"
    )
    client.post(
        "/v1/transactions/import",
        headers=headers,
        data={"connection_id": conn["id"], "consent_id": consent["id"], "commit": "true"},
        files={"file": ("rb.csv", csv_data, "text/csv")},
    )
    tx_id = client.get("/v1/transactions", headers=headers).json()["items"][0]["id"]
    assess = client.post("/v1/risk/assess", headers=headers, json={"transaction_id": tx_id}).json()

    def _fail(*args, **kwargs):
        raise SQLAlchemyError("Simulated DB error")

    monkeypatch.setattr(alert_service, "dispatch_in_app_notification", _fail)
    resp = client.post(
        "/v1/alerts/ingest/sentinel", headers=headers, json={"assessment_id": assess["id"]}
    )
    assert resp.status_code == 500
    assert resp.json()["error"]["code"] == "ALERT_INGEST_FAILED"

    with Session(test_engine) as session:
        assert len(session.scalars(select(Alert)).all()) == 0
