"""Security, concurrency, correlation-window, and immutability tests for ARTHA ALERT."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Alert, AlertEscalation, User


def _reg_login(client: TestClient, email: str) -> dict[str, str]:
    client.post("/v1/auth/register", json={"email": email, "password": "StrongPassword!123"})
    tok = client.post(
        "/v1/auth/login", json={"identifier": email, "password": "StrongPassword!123"}
    ).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def _setup_txn_assess_and_trace(client: TestClient, headers: dict[str, str]):
    conn = client.post("/v1/connections", headers=headers, json={"provider_id": "csv_statement"}).json()
    consent = client.post(
        "/v1/consents",
        headers=headers,
        json={
            "provider_id": "csv_statement",
            "connection_id": conn["id"],
            "purpose": "Security test",
            "scope": {"transactions": "ingest"},
        },
    ).json()
    csv_data = (
        b"date,amount,direction,channel,counterparty,transaction_id\n"
        b"2026-12-23T08:00:00+05:30,60000.00,debit,UPI,sec_cp@okaxis,SEC_AL_TX1\n"
    )
    client.post(
        "/v1/transactions/import",
        headers=headers,
        data={"connection_id": conn["id"], "consent_id": consent["id"], "commit": "true"},
        files={"file": ("sec.csv", csv_data, "text/csv")},
    )
    tx_id = client.get("/v1/transactions", headers=headers).json()["items"][0]["id"]
    assess = client.post("/v1/risk/assess", headers=headers, json={"transaction_id": tx_id}).json()
    client.post("/v1/trace/graph/build", headers=headers)
    rel = client.get("/v1/trace/graph/edges", headers=headers).json()[0]
    return tx_id, assess, rel


def test_closed_alert_and_expired_window_do_not_correlate_plus_exposure_no_double_count(
    client: TestClient, test_engine
) -> None:
    headers_u = _reg_login(client, "al_sec_u@example.test")
    headers_an = _reg_login(client, "al_sec_an@example.test")

    with Session(test_engine) as session:
        an = session.scalar(select(User).where(User.email == "al_sec_an@example.test"))
        assert an is not None
        an.role = "analyst"
        session.commit()

    tx_id, assess_1, rel = _setup_txn_assess_and_trace(client, headers_u)
    # Create a second assessment on the same transaction to test correlation boundaries
    assess_2 = client.post("/v1/risk/assess", headers=headers_u, json={"transaction_id": tx_id}).json()

    # Ingest first assessment + trace relationship -> correlated into 1 alert, exposure not doubled
    al1 = client.post(
        "/v1/alerts/ingest/sentinel", headers=headers_u, json={"assessment_id": assess_1["id"]}
    ).json()
    al1_tr = client.post(
        "/v1/alerts/ingest/trace", headers=headers_u, json={"relationship_id": rel["id"]}
    ).json()
    assert al1_tr["id"] == al1["id"]
    assert al1_tr["financial_exposure_minor"] == 6_000_000  # Not doubled to 12,000,000

    # Resolve al1 -> subsequent assess_2 must NOT correlate into closed alert
    client.post(f"/v1/alerts/{al1['id']}/acknowledge", headers=headers_u)
    client.post(
        f"/v1/alerts/{al1['id']}/resolve",
        headers=headers_an,
        json={"reason": "Resolved before new finding"},
    )
    al2 = client.post(
        "/v1/alerts/ingest/sentinel", headers=headers_u, json={"assessment_id": assess_2["id"]}
    ).json()
    assert al2["id"] != al1["id"]

    # Force al2 outside 24h correlation window -> assess_3 creates a separate alert
    assess_3 = client.post("/v1/risk/assess", headers=headers_u, json={"transaction_id": tx_id}).json()
    with Session(test_engine) as session:
        rec = session.get(Alert, uuid.UUID(al2["id"]))
        assert rec is not None
        rec.created_at = datetime.now(UTC) - timedelta(hours=48)
        session.commit()

    al3 = client.post(
        "/v1/alerts/ingest/sentinel", headers=headers_u, json={"assessment_id": assess_3["id"]}
    ).json()
    assert al3["id"] != al2["id"]


def test_concurrent_transition_conflict_repeated_escalation_and_idempotent_assign(
    client: TestClient, test_engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers_u = _reg_login(client, "al_conc_u@example.test")
    headers_b = _reg_login(client, "al_conc_b@example.test")
    headers_an = _reg_login(client, "al_conc_an@example.test")

    with Session(test_engine) as session:
        an = session.scalar(select(User).where(User.email == "al_conc_an@example.test"))
        assert an is not None
        an.role = "analyst"
        an_id = str(an.id)
        session.commit()

    _, assess, _ = _setup_txn_assess_and_trace(client, headers_u)
    al = client.post(
        "/v1/alerts/ingest/sentinel", headers=headers_u, json={"assessment_id": assess["id"]}
    ).json()

    # Idempotent assignment: assigning same analyst twice does not duplicate notification
    client.post(f"/v1/alerts/{al['id']}/assign", headers=headers_an, json={"analyst_id": an_id})
    client.post(f"/v1/alerts/{al['id']}/assign", headers=headers_an, json={"analyst_id": an_id})
    notifs_an = client.get("/v1/notifications", headers=headers_an).json()
    assert len(notifs_an) == 1

    # Repeated escalation rejected with 409 ALREADY_ESCALATED
    assert (
        client.post(
            f"/v1/alerts/{al['id']}/escalate",
            headers=headers_an,
            json={"reason": "First escalation"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/v1/alerts/{al['id']}/escalate",
            headers=headers_an,
            json={"reason": "Duplicate escalation"},
        ).status_code
        == 409
    )
    with Session(test_engine) as session:
        escs = session.scalars(
            select(AlertEscalation).where(AlertEscalation.alert_id == uuid.UUID(al["id"]))
        ).all()
        assert len(escs) == 1

    # User B cannot bulk-mark User A's notifications read
    notifs_u = client.get("/v1/notifications", headers=headers_u).json()
    bulk_b = client.post(
        "/v1/notifications/read-bulk",
        headers=headers_b,
        json={"notification_ids": [n["id"] for n in notifs_u]},
    )
    assert bulk_b.status_code == 200
    assert bulk_b.json()["marked_read"] == 0

    # History & comments cannot be deleted/edited via API
    assert client.delete(f"/v1/alerts/{al['id']}/history", headers=headers_an).status_code == 405
    assert client.delete(f"/v1/alerts/{al['id']}/comments", headers=headers_an).status_code == 405

    # Simulate concurrent status update conflict (0 rows matched by compare-and-swap)
    from app.modules.artha_alert import service as al_svc

    orig_exec = Session.execute

    class _ZeroRowResult:
        rowcount = 0

    def _mock_exec(self, stmt, *args, **kwargs):
        if "UPDATE alerts" in str(stmt):
            return _ZeroRowResult()
        return orig_exec(self, stmt, *args, **kwargs)

    monkeypatch.setattr(Session, "execute", _mock_exec)
    conflict = client.post(
        f"/v1/alerts/{al['id']}/status",
        headers=headers_an,
        json={"to_status": "IN_REVIEW", "reason": "Concurrent update"},
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "CONCURRENT_STATUS_CONFLICT"
    assert al_svc is not None
