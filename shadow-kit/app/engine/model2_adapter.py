"""Controlled adapter invoking the exact production Model 2 detector (m2-1.0.0).

Reuses:
- intelligence.features.TxnRecord
- app.modules.artha_anomaly_detection.baseline_service (compute_baseline_snapshot, is_causal_prior_transaction)
- app.modules.artha_anomaly_detection.feature_extractor (extract_anomaly_features)
- app.modules.artha_anomaly_detection.detector (detect_transaction_anomalies, DETECTION_METHOD, MODEL_VERSION)
- app.modules.artha_anomaly_detection.explainer (build_anomaly_summary)

Zero detector logic is duplicated.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[3]
for _p in (str(_REPO_ROOT), str(_REPO_ROOT / "backend")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app.ingestion.mapper import CanonicalShadowTransaction
from app.modules.artha_anomaly_detection.baseline_service import (
    BASELINE_VERSION,
    DEFAULT_WINDOW_DAYS,
    compute_baseline_snapshot,
    is_causal_prior_transaction,
)
from app.modules.artha_anomaly_detection.detector import (
    DETECTION_METHOD,
    MODEL_VERSION,
    detect_transaction_anomalies,
)
from app.modules.artha_anomaly_detection.explainer import build_anomaly_summary
from app.modules.artha_anomaly_detection.feature_extractor import (
    extract_anomaly_features,
)
from intelligence.features import TxnRecord


@dataclass(frozen=True)
class Model2EvaluationOutput:
    tx_ref: str
    customer_ref: str
    account_ref: str
    occurred_at_iso: str
    direction: str
    merchant_category: str | None
    status: str
    anomaly_score: Decimal | None
    baseline_quality: str
    confidence_level: str
    detection_method: str
    model_version: str
    baseline_version: str
    indicator_codes: tuple[str, ...]
    indicator_categories: tuple[str, ...]
    explanation: str
    limitations: tuple[str, ...]


def to_txn_record(tx: CanonicalShadowTransaction) -> TxnRecord:
    return TxnRecord(
        id=tx.tx_uuid,
        amount_minor=tx.amount_minor,
        direction=tx.direction.lower(),
        transaction_type=tx.transaction_type,
        counterparty=tx.beneficiary_ref,
        occurred_at=tx.occurred_at,
    )


def evaluate_with_model2(
    target: CanonicalShadowTransaction,
    customer_history: list[CanonicalShadowTransaction],
) -> Model2EvaluationOutput:
    """Evaluate a single canonical transaction against strictly causal customer history."""
    target_rec = to_txn_record(target)
    prior_recs = [
        to_txn_record(h)
        for h in customer_history
        if h.customer_ref == target.customer_ref
        and is_causal_prior_transaction(
            to_txn_record(h),
            as_of_utc=target_rec.occurred_at,
            exclude_transaction_id=target_rec.id,
        )
    ]

    snapshot = compute_baseline_snapshot(
        prior_recs,
        as_of=target_rec.occurred_at,
        exclude_transaction_id=target_rec.id,
        window_days=DEFAULT_WINDOW_DAYS,
    )
    ctx = extract_anomaly_features(target_rec, prior_recs, snapshot)
    result = detect_transaction_anomalies(target_rec, ctx)
    summary = build_anomaly_summary(result)

    return Model2EvaluationOutput(
        tx_ref=target.tx_ref,
        customer_ref=target.customer_ref,
        account_ref=target.account_ref,
        occurred_at_iso=target.occurred_at.isoformat(),
        direction=target.direction,
        merchant_category=target.merchant_category,
        status=result.status,
        anomaly_score=result.anomaly_score,
        baseline_quality=result.baseline_quality,
        confidence_level=result.confidence_level,
        detection_method=DETECTION_METHOD,
        model_version=MODEL_VERSION,
        baseline_version=BASELINE_VERSION,
        indicator_codes=tuple(ind.indicator_code for ind in result.indicators),
        indicator_categories=tuple(ind.category for ind in result.indicators),
        explanation=summary,
        limitations=tuple(result.limitations),
    )
