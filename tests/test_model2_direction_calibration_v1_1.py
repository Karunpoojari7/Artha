"""Regression tests for Model 2 m2-1.1.0 direction-aware debit/credit baseline calibration."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from app.modules.artha_anomaly_detection.baseline_service import (
    compute_baseline_snapshot,
)
from app.modules.artha_anomaly_detection.detector import (
    MODEL_VERSION,
    MODEL_VERSION_DIRECTION_CALIBRATED,
    detect_transaction_anomalies,
    detect_transaction_anomalies_v1_1,
)
from app.modules.artha_anomaly_detection.feature_extractor import extract_anomaly_features
from intelligence.features import TxnRecord


def _make_tx(
    *,
    tx_id: uuid.UUID | None = None,
    amount_minor: int,
    direction: str,
    occurred_at: datetime,
    counterparty: str = "MERCHANT_A",
    tx_type: str = "UPI",
) -> TxnRecord:
    return TxnRecord(
        id=tx_id or uuid.uuid4(),
        amount_minor=amount_minor,
        direction=direction,
        transaction_type=tx_type,
        counterparty=counterparty,
        occurred_at=occurred_at,
    )


def test_causal_direction_baseline_excludes_target_and_future() -> None:
    base_time = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    target_id = uuid.uuid4()
    priors = [
        _make_tx(amount_minor=30_000, direction="debit", occurred_at=base_time + timedelta(days=i))
        for i in range(5)
    ] + [
        _make_tx(
            amount_minor=8_000_000,
            direction="credit",
            occurred_at=base_time + timedelta(days=i * 10),
            counterparty="EMPLOYER_PAYROLL",
            tx_type="NEFT",
        )
        for i in range(2)
    ]
    target = _make_tx(
        tx_id=target_id,
        amount_minor=8_000_000,
        direction="credit",
        occurred_at=base_time + timedelta(days=25),
        counterparty="EMPLOYER_PAYROLL",
        tx_type="NEFT",
    )
    future = _make_tx(
        amount_minor=99_999_999,
        direction="credit",
        occurred_at=base_time + timedelta(days=30),
        counterparty="FUTURE_TX",
    )

    snap = compute_baseline_snapshot(
        [*priors, target, future],
        as_of=target.occurred_at,
        exclude_transaction_id=target.id,
    )
    assert snap.debit_sample_count == 5
    assert snap.debit_median_minor == 30_000
    assert snap.credit_sample_count == 2
    assert snap.credit_median_minor == 8_000_000
    assert "FUTURE_TX" not in snap.known_counterparties


def test_recurring_salary_credit_eliminates_fp_in_v1_1_while_preserving_v1_0() -> None:
    base_time = datetime(2026, 11, 1, 9, 0, tzinfo=UTC)
    history = [
        _make_tx(
            amount_minor=35_000,
            direction="debit",
            occurred_at=base_time + timedelta(days=i),
            counterparty=f"SHOP_{i % 3}",
        )
        for i in range(15)
    ] + [
        _make_tx(
            amount_minor=8_000_000,
            direction="credit",
            occurred_at=base_time + timedelta(days=1),
            counterparty="ACME_PAYROLL",
            tx_type="NEFT",
        ),
        _make_tx(
            amount_minor=8_000_000,
            direction="credit",
            occurred_at=base_time + timedelta(days=14),
            counterparty="ACME_PAYROLL",
            tx_type="NEFT",
        ),
    ]
    salary = _make_tx(
        amount_minor=8_000_000,
        direction="credit",
        occurred_at=base_time + timedelta(days=20),
        counterparty="ACME_PAYROLL",
        tx_type="NEFT",
    )

    snap = compute_baseline_snapshot(history, as_of=salary.occurred_at, exclude_transaction_id=salary.id)
    ctx = extract_anomaly_features(salary, history, snap)

    v1_0 = detect_transaction_anomalies(salary, ctx)
    assert v1_0.model_version == MODEL_VERSION
    assert any(i.indicator_code == "ANOM-AMT-001" for i in v1_0.indicators)

    v1_1 = detect_transaction_anomalies_v1_1(salary, ctx)
    assert v1_1.model_version == MODEL_VERSION_DIRECTION_CALIBRATED
    assert not any(i.indicator_code.startswith("ANOM-AMT-") for i in v1_1.indicators)


def test_irregular_bonus_and_anomalous_debit_and_sparse_fallback_in_v1_1() -> None:
    base_time = datetime(2026, 11, 1, 9, 0, tzinfo=UTC)
    history = [
        _make_tx(amount_minor=30_000, direction="debit", occurred_at=base_time + timedelta(days=i))
        for i in range(12)
    ] + [
        _make_tx(
            amount_minor=8_000_000,
            direction="credit",
            occurred_at=base_time + timedelta(days=2),
            counterparty="ACME_PAYROLL",
            tx_type="NEFT",
        ),
        _make_tx(
            amount_minor=8_000_000,
            direction="credit",
            occurred_at=base_time + timedelta(days=10),
            counterparty="ACME_PAYROLL",
            tx_type="NEFT",
        ),
    ]

    # Irregular bonus credit (45,000,000 vs 8,000,000 credit median)
    bonus = _make_tx(
        amount_minor=45_000_000,
        direction="credit",
        occurred_at=base_time + timedelta(days=15),
        counterparty="ACME_PAYROLL",
        tx_type="NEFT",
    )
    snap_bonus = compute_baseline_snapshot(history, as_of=bonus.occurred_at, exclude_transaction_id=bonus.id)
    res_bonus = detect_transaction_anomalies_v1_1(bonus, extract_anomaly_features(bonus, history, snap_bonus))
    amt_ind = next(i for i in res_bonus.indicators if i.indicator_code == "ANOM-AMT-001")
    assert amt_ind.evidence_json["baseline_scope"] == "credit"

    # High-value anomalous debit (2,500,000 vs 30,000 debit median)
    big_debit = _make_tx(
        amount_minor=2_500_000,
        direction="debit",
        occurred_at=base_time + timedelta(days=16),
        counterparty="MERCHANT_A",
    )
    snap_debit = compute_baseline_snapshot(history, as_of=big_debit.occurred_at, exclude_transaction_id=big_debit.id)
    res_debit = detect_transaction_anomalies_v1_1(
        big_debit, extract_anomaly_features(big_debit, history, snap_debit)
    )
    debit_ind = next(i for i in res_debit.indicators if i.indicator_code == "ANOM-AMT-001")
    assert debit_ind.evidence_json["baseline_scope"] == "debit"

    # Sparse credit history (< 2 credits) -> falls back to combined baseline
    sparse_history = [
        _make_tx(amount_minor=30_000, direction="debit", occurred_at=base_time + timedelta(days=i))
        for i in range(6)
    ] + [
        _make_tx(
            amount_minor=8_000_000,
            direction="credit",
            occurred_at=base_time + timedelta(days=1),
            counterparty="ACME_PAYROLL",
        )
    ]
    second_credit = _make_tx(
        amount_minor=8_000_000,
        direction="credit",
        occurred_at=base_time + timedelta(days=10),
        counterparty="ACME_PAYROLL",
    )
    snap_sparse = compute_baseline_snapshot(
        sparse_history, as_of=second_credit.occurred_at, exclude_transaction_id=second_credit.id
    )
    res_sparse = detect_transaction_anomalies_v1_1(
        second_credit, extract_anomaly_features(second_credit, sparse_history, snap_sparse)
    )
    sparse_ind = next(i for i in res_sparse.indicators if i.indicator_code == "ANOM-AMT-001")
    assert sparse_ind.evidence_json["baseline_scope"] == "combined_fallback"
    assert any("fell back to combined baseline" in note for note in res_sparse.limitations)
