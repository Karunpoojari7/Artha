"""Security, privacy, causality, and replay tests for ARTHA Model 2 shadow-kit."""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

_REPO_ROOT = Path(__file__).resolve().parents[1]
_SHADOW_ROOT = _REPO_ROOT / "shadow-kit"
if str(_SHADOW_ROOT) not in sys.path:
    sys.path.insert(0, str(_SHADOW_ROOT))

from adapters.canonical_mapper import (
    ConsentError,
    SaltConfigurationError,
    map_record_to_canonical,
    to_minor_units,
)
from adapters.real_data_loader import load_real_transactions
from adapters.webhook_shadow_receiver import create_shadow_webhook_app
from engine.shadow_runner import run_shadow_replay


def test_canonical_mapping_minor_units_and_consent_enforcement(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SHADOW_HASH_SALT", "test-salt-value-999")

    # Exact Decimal minor-unit conversion (no float rounding bugs)
    assert to_minor_units("19.99", amount_unit="major") == 1999
    assert to_minor_units("0.10", amount_unit="major") == 10
    assert to_minor_units("2500", amount_unit="minor") == 2500

    with pytest.raises(ValueError):
        to_minor_units("-5.00", amount_unit="major")

    # Revoked / missing consent raises ConsentError (PermissionError)
    with pytest.raises(ConsentError):
        map_record_to_canonical(
            {
                "tx_id": "bank-tx-1",
                "txn_date": "2026-12-20T10:00:00Z",
                "dr_cr": "DR",
                "amount": "150.25",
                "user_id": "CUST_RAW_12345",
                "acct_id": "ACCT_RAW_99999",
                "counterparty_id": "BEN_RAW_888",
                "channel": "upi",
                "consent_active": "revoked",
            }
        )

    mapped = map_record_to_canonical(
        {
            "tx_id": "bank-tx-2",
            "txn_date": "2026-12-20T10:00:00Z",
            "dr_cr": "DR",
            "amount": "150.25",
            "user_id": "CUST_RAW_12345",
            "acct_id": "ACCT_RAW_99999",
            "counterparty_id": "BEN_RAW_888",
            "channel": "upi",
            "consent_active": True,
        }
    )
    assert mapped.amount_minor == 15025
    assert mapped.direction == "DEBIT"
    assert mapped.channel == "UPI"
    assert "CUST_RAW_12345" not in mapped.user_ref
    assert "ACCT_RAW_99999" not in mapped.account_ref
    assert "BEN_RAW_888" not in (mapped.beneficiary_ref or "")


def test_fail_closed_when_salt_or_api_key_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SHADOW_HASH_SALT", raising=False)
    monkeypatch.delenv("SHADOW_API_KEY", raising=False)

    with pytest.raises(SaltConfigurationError):
        map_record_to_canonical(
            {
                "tx_id": "bank-tx-3",
                "txn_date": "2026-12-20T10:00:00Z",
                "dr_cr": "CR",
                "amount": "500.00",
                "user_id": "CUST_1",
                "acct_id": "ACCT_1",
                "consent_active": True,
            },
            raw_ids_enabled=True,
        )

    client = TestClient(create_shadow_webhook_app())
    r_unavail = client.post(
        "/shadow/v1/events",
        headers={"X-Shadow-API-Key": "anything"},
        json={"event": {}},
    )
    assert r_unavail.status_code == 503

    monkeypatch.setenv("SHADOW_API_KEY", "shadow-secret-key")
    monkeypatch.setenv("SHADOW_HASH_SALT", "shadow-salt-key")

    r_unauth = client.post("/shadow/v1/events", json={"event": {}})
    assert r_unauth.status_code == 401

    r_revoked = client.post(
        "/shadow/v1/events",
        headers={"X-Shadow-API-Key": "shadow-secret-key"},
        json={
            "event": {
                "tx_id": "wh-1",
                "txn_date": "2026-12-20T10:00:00Z",
                "dr_cr": "DR",
                "amount": "100.00",
                "user_id": "RAW_USER_A",
                "acct_id": "RAW_ACCT_A",
                "consent_active": False,
            }
        },
    )
    assert r_revoked.status_code == 403
    assert r_revoked.json()["detail"]["code"] == "CONSENT_REQUIRED_OR_REVOKED"


def test_causal_ordering_no_pii_logging_and_e2e_replay(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setenv("SHADOW_HASH_SALT", "e2e-shadow-salt")
    caplog.set_level(logging.DEBUG)

    csv_file = tmp_path / "partner_export.csv"
    lines = [
        "tx_id,txn_date,dr_cr,amount,user_id,acct_id,counterparty_id,channel,consent_active",
        "00000000-0000-0000-0000-000000000001,2026-12-10T10:00:00Z,DR,1000.00,RAW_CUST_77,RAW_ACC_77,RAW_BEN_1,UPI,true",
        "00000000-0000-0000-0000-000000000002,2026-12-11T10:00:00Z,DR,1050.00,RAW_CUST_77,RAW_ACC_77,RAW_BEN_1,UPI,true",
        "00000000-0000-0000-0000-000000000003,2026-12-12T10:00:00Z,DR,980.00,RAW_CUST_77,RAW_ACC_77,RAW_BEN_1,UPI,true",
        "00000000-0000-0000-0000-000000000004,2026-12-13T10:00:00Z,DR,1020.00,RAW_CUST_77,RAW_ACC_77,RAW_BEN_1,UPI,true",
        "00000000-0000-0000-0000-000000000005,2026-12-14T10:00:00Z,DR,1010.00,RAW_CUST_77,RAW_ACC_77,RAW_BEN_1,UPI,true",
        # Equal timestamp tie-breaker + salary credit
        "00000000-0000-0000-0000-000000000006,2026-12-15T10:00:00Z,CR,50000.00,RAW_CUST_77,RAW_ACC_77,RAW_EMP_1,NEFT,true",
        "00000000-0000-0000-0000-000000000007,2026-12-15T10:00:00Z,CR,50000.00,RAW_CUST_77,RAW_ACC_77,RAW_EMP_1,NEFT,true",
        "00000000-0000-0000-0000-000000000008,2026-12-16T10:00:00Z,CR,50000.00,RAW_CUST_77,RAW_ACC_77,RAW_EMP_1,NEFT,true",
        # Revoked consent row & malformed row must be quarantined/rejected
        "00000000-0000-0000-0000-000000000009,2026-12-17T10:00:00Z,DR,500.00,RAW_CUST_77,RAW_ACC_77,RAW_BEN_2,UPI,false",
        "00000000-0000-0000-0000-000000000010,bad-date,DR,500.00,RAW_CUST_77,RAW_ACC_77,RAW_BEN_2,UPI,true",
    ]
    csv_file.write_text("\n".join(lines), encoding="utf-8")

    txs, load_summary = load_real_transactions(
        csv_file,
        mapping_path=_SHADOW_ROOT / "mappings" / "generic_bank_csv.example.json",
        raw_ids_enabled=True,
    )
    assert load_summary.total_rows == 10
    assert load_summary.loaded_count == 8
    assert load_summary.rejected_consent_count == 1
    assert load_summary.quarantined_malformed_count == 1
    assert [str(t.tx_id) for t in txs][-3:] == [
        "00000000-0000-0000-0000-000000000006",
        "00000000-0000-0000-0000-000000000007",
        "00000000-0000-0000-0000-000000000008",
    ]

    out_dir = tmp_path / "shadow_out"
    summary = run_shadow_replay(txs, load_summary=load_summary, out_dir=out_dir)

    assert summary["evaluation_mode"] == "read_only_shadow"
    assert summary["live_traffic_blocked"] is False
    assert summary["model_version"] == "m2-1.0.0"
    assert summary["direction_split_diagnostic"]["credit_inflows_attenuated"] >= 1

    exec_json = json.loads((out_dir / "executive_summary.json").read_text(encoding="utf-8"))
    bundle_text = (out_dir / "evidence_bundle.jsonl").read_text(encoding="utf-8")
    brief_text = (out_dir / "bank_pilot_brief.md").read_text(encoding="utf-8")

    assert exec_json["unique_users"] == 1
    assert "Read-only shadow evaluation on provided real-world anonymized data; no live traffic blocked" in brief_text
    # Zero raw PII in outputs or logs
    for raw_pii in ("RAW_CUST_77", "RAW_ACC_77", "RAW_BEN_1", "RAW_EMP_1"):
        assert raw_pii not in bundle_text
        assert raw_pii not in brief_text
        assert raw_pii not in caplog.text
