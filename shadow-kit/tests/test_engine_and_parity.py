"""Tests for Model 2 adapter parity, causal replay, and isolated direction diagnostics."""

from __future__ import annotations

import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

_SHADOW_ROOT = Path(__file__).resolve().parents[1]
_REPO_ROOT = _SHADOW_ROOT.parent
for _p in (str(_SHADOW_ROOT), str(_REPO_ROOT), str(_REPO_ROOT / "backend")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app.engine.causal_replay import run_causal_replay
from app.engine.direction_diagnostics import compute_direction_diagnostics
from app.engine.model2_adapter import evaluate_with_model2, to_txn_record
from app.ingestion.csv_loader import load_csv_dataset
from app.modules.artha_anomaly_detection.baseline_service import (
    compute_baseline_snapshot,
)
from app.modules.artha_anomaly_detection.detector import detect_transaction_anomalies
from app.modules.artha_anomaly_detection.feature_extractor import (
    extract_anomaly_features,
)
from app.privacy.consent import load_approval_file


def test_adapter_parity_with_production_model2_and_causal_replay(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SHADOW_HASH_SECRET", "parity-test-hmac-secret-999")
    ingested = load_csv_dataset(
        _SHADOW_ROOT / "sample_data" / "synthetic_bank_transactions.csv",
        mapping_path=_SHADOW_ROOT / "config" / "generic_bank_csv.example.json",
        organization_id="synthetic_pilot_bank",
    )
    approval = load_approval_file(_SHADOW_ROOT / "sample_data" / "sample_approval.json")
    replay = run_causal_replay(ingested.transactions, approval=approval, scope="customer")

    assert replay.unique_customers == 2
    assert len(replay.items) == 10

    # Verify parity on the final SYN_CUST_001 transaction against direct production calls
    cust1_txs = [
        tx
        for tx in ingested.transactions
        if tx.customer_ref == ingested.transactions[0].customer_ref
    ]
    cust1_txs.sort(key=lambda t: (t.occurred_at, str(t.tx_uuid)))
    target = cust1_txs[-1]
    prior = cust1_txs[:-1]

    adapter_out = evaluate_with_model2(target, prior)
    prod_target = to_txn_record(target)
    prod_prior = [to_txn_record(p) for p in prior]
    prod_snap = compute_baseline_snapshot(
        prod_prior, as_of=prod_target.occurred_at, exclude_transaction_id=prod_target.id
    )
    prod_ctx = extract_anomaly_features(prod_target, prod_prior, prod_snap)
    prod_res = detect_transaction_anomalies(prod_target, prod_ctx)

    assert adapter_out.status == prod_res.status
    assert adapter_out.anomaly_score == prod_res.anomaly_score
    assert adapter_out.model_version == "m2-1.0.0"
    assert adapter_out.indicator_codes == tuple(i.indicator_code for i in prod_res.indicators)

    # Customer 2 had only 2 txns -> INSUFFICIENT_DATA (isolated from Customer 1)
    cust2_items = [
        it for it in replay.items if it.transaction.customer_ref != ingested.transactions[0].customer_ref
    ]
    assert all(it.output.status == "INSUFFICIENT_DATA" for it in cust2_items)

    diag = compute_direction_diagnostics(ingested.transactions)
    assert diag.debit_count == 9
    assert diag.credit_count == 1
    assert diag.missing_directions == []
    assert diag.credit_median_minor == 5_500_000
    assert datetime.now(UTC) > timedelta(seconds=1) + datetime(2020, 1, 1, tzinfo=UTC)
