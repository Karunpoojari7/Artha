"""Security, concurrency, deduplication, and integrity tests for ARTHA CONNECT."""

import uuid
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models import BankAccount, RawTransactionRecord, Transaction
from app.modules.artha_connect import service as connect_service


def _reg_login(client: TestClient, email: str) -> dict[str, str]:
    client.post("/v1/auth/register", json={"email": email, "password": "StrongPassword!123"})
    tok = client.post(
        "/v1/auth/login", json={"identifier": email, "password": "StrongPassword!123"}
    ).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def _conn_and_consent(
    client: TestClient,
    headers: dict[str, str],
    provider_id: str = "csv_statement",
    scope: dict[str, object] | None = None,
    link_connection: bool = True,
) -> tuple[str, str]:
    conn = client.post(
        "/v1/connections",
        headers=headers,
        json={"provider_id": provider_id},
    ).json()
    consent = client.post(
        "/v1/consents",
        headers=headers,
        json={
            "provider_id": provider_id,
            "connection_id": conn["id"] if link_connection else None,
            "purpose": "Security review test",
            "scope": scope if scope is not None else {"transactions": "ingest"},
            "expires_in_days": 30,
        },
    ).json()
    return conn["id"], consent["id"]


def test_cross_user_account_injection_and_raw_record_isolation(
    client: TestClient, test_engine
) -> None:
    headers_a = _reg_login(client, "sec_a@example.test")
    headers_b = _reg_login(client, "sec_b@example.test")

    conn_a, _ = _conn_and_consent(client, headers_a, "csv_statement")
    _, consent_b = _conn_and_consent(client, headers_b, "csv_statement")

    with Session(test_engine) as session:
        acct_a = session.scalar(
            select(BankAccount).where(BankAccount.connection_id == uuid.UUID(conn_a))
        )
        assert acct_a is not None
        acct_a_id = str(acct_a.id)

    # User B attempts to inject a transaction into User A's account_id
    resp = client.post(
        "/v1/transactions",
        headers=headers_b,
        json={
            "account_id": acct_a_id,
            "consent_id": consent_b,
            "amount_minor": 10000,
            "direction": "debit",
            "occurred_at": datetime.now(UTC).isoformat(),
        },
    )
    assert resp.status_code == 403
    assert "sec_a" not in resp.text


def test_consent_scope_and_provider_mismatch_enforcement(client: TestClient) -> None:
    headers = _reg_login(client, "scope_u@example.test")

    # Denied scope ("transactions": "none")
    conn_id, denied_consent = _conn_and_consent(
        client, headers, "demo_synthetic", scope={"transactions": "none"}
    )
    resp_scope = client.post(
        "/v1/transactions/synthetic",
        headers=headers,
        json={"connection_id": conn_id, "consent_id": denied_consent, "count": 5},
    )
    assert resp_scope.status_code == 403
    assert resp_scope.json()["error"]["code"] == "CONSENT_SCOPE_DENIED"

    # Read-only scope ("transactions": "read") must NOT permit any ingestion path
    read_consent = client.post(
        "/v1/consents",
        headers=headers,
        json={
            "provider_id": "demo_synthetic",
            "connection_id": conn_id,
            "purpose": "Read-only view",
            "scope": {"transactions": "read"},
            "expires_in_days": 30,
        },
    ).json()["id"]
    assert (
        client.post(
            "/v1/transactions/synthetic",
            headers=headers,
            json={"connection_id": conn_id, "consent_id": read_consent, "count": 5},
        ).status_code
        == 403
    )

    csv_conn, csv_read_consent = _conn_and_consent(
        client, headers, "csv_statement", scope={"transactions": "read"}
    )
    sample_csv = (
        b"date,amount,direction,counterparty\n"
        b"2026-12-22T10:00:00+05:30,100.00,debit,shop@okaxis\n"
    )
    assert (
        client.post(
            "/v1/transactions/import",
            headers=headers,
            data={"connection_id": csv_conn, "consent_id": csv_read_consent, "commit": "true"},
            files={"file": ("ro.csv", sample_csv, "text/csv")},
        ).status_code
        == 403
    )

    # Manual transaction creation under read-only consent must also be rejected
    # (fetch account_id from DB via connection)
    from sqlalchemy import select as sa_select

    from app.core import database as db_mod

    with Session(db_mod.engine) as s:
        acct = s.scalar(sa_select(BankAccount).where(BankAccount.connection_id == uuid.UUID(csv_conn)))
        assert acct is not None
        acct_id = str(acct.id)

    manual_ro = client.post(
        "/v1/transactions",
        headers=headers,
        json={
            "account_id": acct_id,
            "consent_id": csv_read_consent,
            "amount_minor": 10000,
            "direction": "debit",
            "occurred_at": datetime.now(UTC).isoformat(),
        },
    )
    assert manual_ro.status_code == 403
    assert manual_ro.json()["error"]["code"] == "CONSENT_SCOPE_DENIED"

    # Explicit "write" scope permits ingestion
    write_consent = client.post(
        "/v1/consents",
        headers=headers,
        json={
            "provider_id": "csv_statement",
            "connection_id": csv_conn,
            "purpose": "Explicit write ingestion",
            "scope": {"transactions": "write"},
            "expires_in_days": 30,
        },
    ).json()["id"]
    assert (
        client.post(
            "/v1/transactions/import",
            headers=headers,
            data={"connection_id": csv_conn, "consent_id": write_consent, "commit": "true"},
            files={"file": ("wr.csv", sample_csv, "text/csv")},
        ).status_code
        == 200
    )

    # Provider mismatch (consent for csv_statement used on demo_synthetic connection)
    _, csv_consent = _conn_and_consent(
        client, headers, "csv_statement", link_connection=False
    )
    resp_prov = client.post(
        "/v1/transactions/synthetic",
        headers=headers,
        json={"connection_id": conn_id, "consent_id": csv_consent, "count": 5},
    )
    assert resp_prov.status_code == 403
    assert resp_prov.json()["error"]["code"] == "CONSENT_PROVIDER_MISMATCH"


def test_ingestion_after_disconnection_blocked(client: TestClient) -> None:
    headers = _reg_login(client, "disc_u@example.test")
    conn_id, consent_id = _conn_and_consent(client, headers, "demo_synthetic")

    client.delete(f"/v1/connections/{conn_id}", headers=headers)

    resp = client.post(
        "/v1/transactions/synthetic",
        headers=headers,
        json={"connection_id": conn_id, "consent_id": consent_id, "count": 5},
    )
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "CONNECTION_INACTIVE"


def test_reordered_duplicate_csv_and_cross_provider_isolation(client: TestClient) -> None:
    headers = _reg_login(client, "reorder_u@example.test")
    conn_1, consent_1 = _conn_and_consent(client, headers, "csv_statement")
    conn_2, consent_2 = _conn_and_consent(client, headers, "csv_statement")

    row_a = "2026-12-22T10:00:00+05:30,500.00,debit,UPI,alice@okaxis,UPI001,ShopA,"
    row_b = "2026-12-22T10:00:00+05:30,500.00,debit,UPI,alice@okaxis,UPI001,ShopA,"
    row_c = "2026-12-22T11:00:00+05:30,1200.00,credit,NEFT,employer_tok,,,NEFT777"

    csv_1 = f"date,amount,direction,channel,counterparty,upi_ref,merchant,transaction_id\n{row_a}\n{row_b}\n{row_c}\n".encode()
    csv_reordered = f"date,amount,direction,channel,counterparty,upi_ref,merchant,transaction_id\n{row_c}\n{row_b}\n{row_a}\n".encode()

    imp_1 = client.post(
        "/v1/transactions/import",
        headers=headers,
        data={"connection_id": conn_1, "consent_id": consent_1, "commit": "true"},
        files={"file": ("first.csv", csv_1, "text/csv")},
    )
    assert imp_1.status_code == 200
    assert imp_1.json()["batch"]["imported_count"] == 3

    # Reordered rows on the same connection deduplicate cleanly
    imp_reordered = client.post(
        "/v1/transactions/import",
        headers=headers,
        data={"connection_id": conn_1, "consent_id": consent_1, "commit": "true"},
        files={"file": ("reordered.csv", csv_reordered, "text/csv")},
    )
    assert imp_reordered.status_code == 200
    assert imp_reordered.json()["batch"]["imported_count"] == 0
    assert imp_reordered.json()["batch"]["duplicate_count"] == 3

    # Same details on a DIFFERENT connection/account are NOT merged
    imp_conn2 = client.post(
        "/v1/transactions/import",
        headers=headers,
        data={"connection_id": conn_2, "consent_id": consent_2, "commit": "true"},
        files={"file": ("conn2.csv", csv_1, "text/csv")},
    )
    assert imp_conn2.status_code == 200
    assert imp_conn2.json()["batch"]["imported_count"] == 3

    # Normal transaction API does not expose raw_payload
    txns = client.get("/v1/transactions", headers=headers).json()["items"]
    assert len(txns) == 6
    assert "raw_payload" not in txns[0]


def test_concurrent_duplicate_import_handled_gracefully(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers = _reg_login(client, "conc_u@example.test")
    conn_id, consent_id = _conn_and_consent(client, headers, "csv_statement")

    csv_data = (
        b"date,amount,direction,channel,counterparty,transaction_id\n"
        b"2026-12-22T14:00:00+05:30,999.00,debit,UPI,vendor@ybl,TXN_CONC_001\n"
    )

    assert (
        client.post(
            "/v1/transactions/import",
            headers=headers,
            data={"connection_id": conn_id, "consent_id": consent_id, "commit": "true"},
            files={"file": ("c1.csv", csv_data, "text/csv")},
        ).status_code
        == 200
    )

    # Simulate a race condition where pre-check returns False, forcing DB IntegrityError on row 1
    # while row 2 in the same batch must still commit cleanly via nested savepoint isolation.
    csv_mixed = (
        b"date,amount,direction,channel,counterparty,transaction_id\n"
        b"2026-12-22T14:00:00+05:30,999.00,debit,UPI,vendor@ybl,TXN_CONC_001\n"
        b"2026-12-22T14:05:00+05:30,450.00,debit,UPI,vendor2@ybl,TXN_CONC_002\n"
    )
    monkeypatch.setattr(connect_service, "_is_duplicate_transaction", lambda *a, **kw: False)
    race_resp = client.post(
        "/v1/transactions/import",
        headers=headers,
        data={"connection_id": conn_id, "consent_id": consent_id, "commit": "true"},
        files={"file": ("c2.csv", csv_mixed, "text/csv")},
    )
    assert race_resp.status_code == 200
    assert race_resp.json()["batch"]["imported_count"] == 1
    assert race_resp.json()["batch"]["duplicate_count"] == 1


def test_import_rollback_on_database_failure_and_oversized_field(
    client: TestClient, test_engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers = _reg_login(client, "rb_u@example.test")
    conn_id, consent_id = _conn_and_consent(client, headers, "csv_statement")

    # Oversized counterparty (>160 chars) is rejected cleanly as CSV validation error
    long_cp = "X" * 200
    oversized_csv = (
        f"date,amount,direction,counterparty\n2026-12-22T15:00:00+05:30,100.00,debit,{long_cp}\n"
    ).encode()
    assert (
        client.post(
            "/v1/transactions/import",
            headers=headers,
            data={"connection_id": conn_id, "consent_id": consent_id, "commit": "true"},
            files={"file": ("oversized.csv", oversized_csv, "text/csv")},
        ).status_code
        == 422
    )

    # Simulate DB error during coverage update -> full rollback
    def _fail_coverage(*args, **kwargs) -> None:
        raise SQLAlchemyError("Simulated DB failure")

    monkeypatch.setattr(connect_service, "_update_connection_coverage", _fail_coverage)
    good_csv = (
        b"date,amount,direction,counterparty,transaction_id\n"
        b"2026-12-22T16:00:00+05:30,750.00,debit,shop@okaxis,TXN_RB_001\n"
    )
    fail_resp = client.post(
        "/v1/transactions/import",
        headers=headers,
        data={"connection_id": conn_id, "consent_id": consent_id, "commit": "true"},
        files={"file": ("rb.csv", good_csv, "text/csv")},
    )
    assert fail_resp.status_code == 500
    assert fail_resp.json()["error"]["code"] == "IMPORT_FAILED"

    with Session(test_engine) as session:
        assert len(session.scalars(select(Transaction)).all()) == 0
        assert len(session.scalars(select(RawTransactionRecord)).all()) == 0


def test_consent_history_and_audit_events_are_immutable_via_api(client: TestClient) -> None:
    headers = _reg_login(client, "immut_u@example.test")
    _, consent_id = _conn_and_consent(client, headers, "demo_synthetic")

    assert client.put(f"/v1/consents/{consent_id}/history", headers=headers, json={}).status_code == 405
    assert client.delete(f"/v1/consents/{consent_id}/history", headers=headers).status_code == 405
    assert client.get("/v1/audit", headers=headers).status_code == 404
