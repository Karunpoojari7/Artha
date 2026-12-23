"""Tests for ARTHA CONNECT: connections, consents, CSV import, deduplication, and synthetic data."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Consent, RawTransactionRecord, Transaction
from app.modules.artha_connect.normalizer import parse_amount_to_paise, sanitize_csv_cell


def _register_and_login(client: TestClient, email: str) -> dict[str, str]:
    client.post(
        "/v1/auth/register",
        json={"email": email, "password": "StrongPassword!123"},
    )
    tok = client.post(
        "/v1/auth/login",
        json={"identifier": email, "password": "StrongPassword!123"},
    ).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def _create_conn_and_consent(
    client: TestClient, headers: dict[str, str], provider_id: str = "csv_statement"
) -> tuple[str, str]:
    conn = client.post(
        "/v1/connections",
        headers=headers,
        json={"provider_id": provider_id, "display_name": f"My {provider_id}"},
    ).json()
    consent = client.post(
        "/v1/consents",
        headers=headers,
        json={
            "provider_id": provider_id,
            "connection_id": conn["id"],
            "purpose": "Personal security analysis",
            "scope": {"transactions": "ingest"},
            "expires_in_days": 30,
        },
    ).json()
    return conn["id"], consent["id"]


def test_paise_precision_and_csv_injection_protection() -> None:
    assert parse_amount_to_paise("2450.75") == 245075
    assert parse_amount_to_paise("₹1,25,000.05") == 12500005
    assert parse_amount_to_paise("0.01") == 1
    with pytest.raises(TypeError):
        parse_amount_to_paise(12.34)
    with pytest.raises(ValueError):
        parse_amount_to_paise("-50.00")

    assert sanitize_csv_cell("=CMD|'/C calc'!A0") == "'=CMD|'/C calc'!A0"
    assert sanitize_csv_cell("+SUM(A1:A2)") == "'+SUM(A1:A2)"
    assert sanitize_csv_cell("Normal Merchant") == "Normal Merchant"


def test_connection_ownership_and_disconnect(client: TestClient) -> None:
    headers_a = _register_and_login(client, "conn_a@example.test")
    headers_b = _register_and_login(client, "conn_b@example.test")

    providers = client.get("/v1/connections/providers", headers=headers_a).json()
    assert all(p["is_live_bank"] is False for p in providers)

    conn_id, consent_id = _create_conn_and_consent(client, headers_a, "demo_synthetic")

    # User B cannot read, update, or disconnect User A's connection
    assert client.get(f"/v1/connections/{conn_id}", headers=headers_b).status_code == 403
    assert (
        client.patch(
            f"/v1/connections/{conn_id}",
            headers=headers_b,
            json={"display_name": "Hijacked"},
        ).status_code
        == 403
    )
    assert client.delete(f"/v1/connections/{conn_id}", headers=headers_b).status_code == 403

    # User A updates and disconnects -> linked consent is also revoked
    upd = client.patch(
        f"/v1/connections/{conn_id}",
        headers=headers_a,
        json={"display_name": "Demo Account"},
    )
    assert upd.status_code == 200
    assert upd.json()["display_name"] == "Demo Account"

    disc = client.delete(f"/v1/connections/{conn_id}", headers=headers_a)
    assert disc.status_code == 200
    assert disc.json()["status"] == "disconnected"

    consent_after = client.get(f"/v1/consents/{consent_id}", headers=headers_a).json()
    assert consent_after["status"] == "revoked"


def test_consent_revocation_and_expiry_block_ingestion(
    client: TestClient, test_engine
) -> None:
    headers = _register_and_login(client, "consent_u@example.test")
    conn_id, consent_id = _create_conn_and_consent(client, headers, "demo_synthetic")

    # Revoke consent
    rev = client.post(f"/v1/consents/{consent_id}/revoke", headers=headers)
    assert rev.status_code == 200
    assert rev.json()["status"] == "revoked"

    hist = client.get(f"/v1/consents/{consent_id}/history", headers=headers).json()
    assert [h["event_type"] for h in hist] == ["consent.created", "consent.revoked"]

    # Attempt synthetic generation under revoked consent -> 403
    gen_rev = client.post(
        "/v1/transactions/synthetic",
        headers=headers,
        json={"connection_id": conn_id, "consent_id": consent_id, "count": 10},
    )
    assert gen_rev.status_code == 403
    assert gen_rev.json()["error"]["code"] == "CONSENT_REVOKED"

    # Create a new consent and force it expired in DB
    consent_2 = client.post(
        "/v1/consents",
        headers=headers,
        json={
            "provider_id": "demo_synthetic",
            "connection_id": conn_id,
            "purpose": "Expiry test",
            "expires_in_days": 1,
        },
    ).json()
    with Session(test_engine) as session:
        rec = session.get(Consent, uuid.UUID(consent_2["id"]))
        assert rec is not None
        rec.expires_at = datetime.now(UTC) - timedelta(minutes=5)
        session.commit()

    gen_exp = client.post(
        "/v1/transactions/synthetic",
        headers=headers,
        json={"connection_id": conn_id, "consent_id": consent_2["id"], "count": 10},
    )
    assert gen_exp.status_code == 403
    assert gen_exp.json()["error"]["code"] == "CONSENT_EXPIRED"


def test_csv_preview_import_deduplication_and_failure_recovery(
    client: TestClient, test_engine
) -> None:
    headers_a = _register_and_login(client, "csv_a@example.test")
    headers_b = _register_and_login(client, "csv_b@example.test")
    conn_id, consent_id = _create_conn_and_consent(client, headers_a, "csv_statement")

    # 1. Invalid CSV (one bad amount) -> rejected atomically, zero transactions saved
    bad_csv = (
        b"date,amount,direction,channel,counterparty,transaction_id\n"
        b"2026-12-20T10:00:00+05:30,500.00,debit,UPI,shop@okaxis,txn_bad_1\n"
        b"2026-12-20T10:05:00+05:30,NOT_A_NUMBER,debit,UPI,shop@okaxis,txn_bad_2\n"
    )

    bad_resp = client.post(
        "/v1/transactions/import",
        headers=headers_a,
        data={"connection_id": conn_id, "consent_id": consent_id, "commit": "true"},
        files={"file": ("bad.csv", bad_csv, "text/csv")},
    )
    assert bad_resp.status_code == 422
    assert bad_resp.json()["error"]["code"] == "CSV_VALIDATION_FAILED"
    assert client.get("/v1/transactions", headers=headers_a).json()["total"] == 0

    # 2. Valid CSV with two identical-amount/same-time rows WITHOUT txn_id (must NOT merge)
    valid_csv = (
        b"date,amount,direction,channel,counterparty,upi_ref,merchant,transaction_id\n"
        b"2026-12-21T09:00:00+05:30,250.50,debit,UPI,cafe@okicici,UPI111,BlueTokai,\n"
        b"2026-12-21T09:00:00+05:30,250.50,debit,UPI,cafe@okicici,UPI111,BlueTokai,\n"
        b"2026-12-21T12:30:00+05:30,1500.00,credit,NEFT,employer_tok,,,NEFT9988\n"
    )

    # Preview only
    prev_resp = client.post(
        "/v1/transactions/import",
        headers=headers_a,
        data={"connection_id": conn_id, "consent_id": consent_id, "commit": "false"},
        files={"file": ("stmt.csv", valid_csv, "text/csv")},
    )
    assert prev_resp.status_code == 200
    assert prev_resp.json()["batch"]["status"] == "preview"
    assert len(prev_resp.json()["preview_rows"]) == 3
    assert client.get("/v1/transactions", headers=headers_a).json()["total"] == 0

    # Commit import
    imp_resp = client.post(
        "/v1/transactions/import",
        headers=headers_a,
        data={"connection_id": conn_id, "consent_id": consent_id, "commit": "true"},
        files={"file": ("stmt.csv", valid_csv, "text/csv")},
    )
    assert imp_resp.status_code == 200
    batch_1 = imp_resp.json()["batch"]
    assert batch_1["imported_count"] == 3
    assert batch_1["duplicate_count"] == 0

    # Re-importing the exact same CSV deduplicates all 3 rows
    reimp_resp = client.post(
        "/v1/transactions/import",
        headers=headers_a,
        data={"connection_id": conn_id, "consent_id": consent_id, "commit": "true"},
        files={"file": ("stmt.csv", valid_csv, "text/csv")},
    )
    assert reimp_resp.status_code == 200
    batch_2 = reimp_resp.json()["batch"]
    assert batch_2["imported_count"] == 0
    assert batch_2["duplicate_count"] == 3

    # Verify RawTransactionRecord preservation & paise precision
    with Session(test_engine) as session:
        raw_count = len(session.scalars(select(RawTransactionRecord)).all())
        txns = session.scalars(select(Transaction).order_by(Transaction.amount_minor.asc())).all()
        assert raw_count == 3
        assert [t.amount_minor for t in txns] == [25050, 25050, 150000]

    # Cross-user isolation: User B cannot view User A's transactions or import batch
    txns_a = client.get("/v1/transactions", headers=headers_a).json()["items"]
    assert client.get("/v1/transactions", headers=headers_b).json()["total"] == 0
    assert client.get(f"/v1/transactions/{txns_a[0]['id']}", headers=headers_b).status_code == 403
    assert (
        client.get(f"/v1/transactions/imports/{batch_1['id']}", headers=headers_b).status_code
        == 403
    )


def test_synthetic_generation_filtering_and_summary(client: TestClient) -> None:
    headers = _register_and_login(client, "syn_u@example.test")
    conn_id, consent_id = _create_conn_and_consent(client, headers, "demo_synthetic")

    gen = client.post(
        "/v1/transactions/synthetic",
        headers=headers,
        json={
            "connection_id": conn_id,
            "consent_id": consent_id,
            "count": 15,
            "include_suspicious_patterns": True,
            "seed": 101,
        },
    )
    assert gen.status_code == 201
    assert gen.json()["imported_count"] == 15

    # Re-running with same seed deduplicates
    gen_dup = client.post(
        "/v1/transactions/synthetic",
        headers=headers,
        json={
            "connection_id": conn_id,
            "consent_id": consent_id,
            "count": 15,
            "include_suspicious_patterns": True,
            "seed": 101,
        },
    )
    assert gen_dup.status_code == 201
    assert gen_dup.json()["imported_count"] == 0
    assert gen_dup.json()["duplicate_count"] == 15

    # Filter & summary
    debits = client.get("/v1/transactions?direction=debit", headers=headers).json()
    assert debits["total"] > 0
    assert all(t["direction"] == "debit" for t in debits["items"])

    summary = client.get("/v1/transactions/summary", headers=headers).json()
    assert summary["total_count"] == 15
    assert summary["debit_count"] + summary["credit_count"] == 15
    assert summary["total_debit_minor"] > 0

    conn_after = client.get(f"/v1/connections/{conn_id}", headers=headers).json()
    assert conn_after["freshness_status"] == "current"
    assert conn_after["coverage_start"] is not None
    assert conn_after["coverage_end"] is not None
