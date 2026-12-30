"""Tests for CSV/JSONL ingestion, explicit bank mapping, validation, and deduplication."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

_SHADOW_ROOT = Path(__file__).resolve().parents[1]
if str(_SHADOW_ROOT) not in sys.path:
    sys.path.insert(0, str(_SHADOW_ROOT))

from app.ingestion.csv_loader import load_csv_dataset
from app.ingestion.jsonl_loader import load_jsonl_dataset
from app.ingestion.validation import ValidationError


def test_csv_and_jsonl_ingestion_dedup_and_malformed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SHADOW_HASH_SECRET", "unit-test-hmac-secret-12345")

    csv_res = load_csv_dataset(
        _SHADOW_ROOT / "sample_data" / "synthetic_bank_transactions.csv",
        mapping_path=_SHADOW_ROOT / "config" / "generic_bank_csv.example.json",
        organization_id="bank_a",
    )
    assert csv_res.loaded_count == 10
    assert csv_res.malformed_count == 0
    assert csv_res.transactions[0].amount_minor == 5_500_000

    # Duplicate & malformed JSONL handling
    jsonl_file = tmp_path / "events.jsonl"
    rows = [
        {
            "customer_id": "C1",
            "account_id": "A1",
            "transaction_id": "T1",
            "amount_minor": 10000,
            "currency": "INR",
            "direction": "DEBIT",
            "transaction_type": "UPI",
            "beneficiary_id": "B1",
            "counterparty_id": "B1",
            "merchant_name": "Shop",
            "merchant_category": "retail",
            "channel": "UPI",
            "occurred_at": "2026-12-10T10:00:00Z",
        },
        {
            "customer_id": "C1",
            "account_id": "A1",
            "transaction_id": "T1",
            "amount_minor": 10000,
            "currency": "INR",
            "direction": "DEBIT",
            "transaction_type": "UPI",
            "beneficiary_id": "B1",
            "counterparty_id": "B1",
            "merchant_name": "Shop",
            "merchant_category": "retail",
            "channel": "UPI",
            "occurred_at": "2026-12-10T10:00:00Z",
        },
        {
            "customer_id": "C1",
            "account_id": "A1",
            "transaction_id": "T2",
            "amount_minor": -50,
            "currency": "INR",
            "direction": "DEBIT",
            "occurred_at": "2026-12-10T11:00:00Z",
        },
    ]
    jsonl_file.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    jsonl_res = load_jsonl_dataset(
        jsonl_file,
        mapping_path=_SHADOW_ROOT / "config" / "generic_bank_jsonl.example.json",
        organization_id="bank_a",
    )
    assert jsonl_res.loaded_count == 1
    assert jsonl_res.duplicate_count == 1
    assert jsonl_res.malformed_count == 1


def test_invalid_mapping_and_oversized_file_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SHADOW_HASH_SECRET", "unit-test-hmac-secret-12345")
    bad_map = tmp_path / "bad_map.json"
    bad_map.write_text(json.dumps({"columns": {"customer_id": "MISSING_COL"}}), encoding="utf-8")

    with pytest.raises(ValidationError):
        load_csv_dataset(
            _SHADOW_ROOT / "sample_data" / "synthetic_bank_transactions.csv",
            mapping_path=bad_map,
            organization_id="bank_a",
        )

    with pytest.raises(ValidationError):
        load_csv_dataset(
            _SHADOW_ROOT / "sample_data" / "synthetic_bank_transactions.csv",
            mapping_path=_SHADOW_ROOT / "config" / "generic_bank_csv.example.json",
            organization_id="bank_a",
            max_file_bytes=50,
        )
