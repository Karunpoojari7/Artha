"""Causal, user-isolated shadow replay engine for ARTHA Model 2 (statistical_behavioral_v1).

Executes read-only evaluation on real-world anonymized/pseudonymized exports without
modifying production m2-1.0.0 scoring or writing to production PostgreSQL tables.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path
from typing import Any

_SHADOW_ROOT = Path(__file__).resolve().parents[1]
_REPO_ROOT = _SHADOW_ROOT.parent
for _p in (str(_SHADOW_ROOT), str(_REPO_ROOT), str(_REPO_ROOT / "backend")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import numpy as np
from adapters.canonical_mapper import CanonicalShadowTx
from adapters.real_data_loader import LoadSummary, load_real_transactions
from app.modules.artha_anomaly_detection.baseline_service import (
    DEFAULT_WINDOW_DAYS,
    compute_baseline_snapshot,
    is_causal_prior_transaction,
)
from app.modules.artha_anomaly_detection.detector import (
    DETECTION_METHOD,
    MODEL_VERSION,
    detect_transaction_anomalies,
)
from app.modules.artha_anomaly_detection.feature_extractor import (
    extract_anomaly_features,
)
from reporters.report_generator import write_shadow_reports

from intelligence.features import TxnRecord, _integer_median


def _to_txn_record(tx: CanonicalShadowTx) -> TxnRecord:
    return TxnRecord(
        id=tx.tx_id,
        amount_minor=tx.amount_minor,
        direction=tx.direction.lower(),
        transaction_type=tx.channel,
        counterparty=tx.beneficiary_ref,
        occurred_at=tx.timestamp_utc,
    )


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    return round(float(np.percentile(np.array(values, dtype=float), pct)), 4)


def run_shadow_replay(
    transactions: list[CanonicalShadowTx],
    *,
    load_summary: LoadSummary | None = None,
    out_dir: Path | None = None,
) -> dict[str, Any]:
    """Run strictly causal, user-isolated Model 2 replay and optional report generation."""
    by_user: dict[str, list[CanonicalShadowTx]] = defaultdict(list)
    for tx in transactions:
        by_user[tx.user_ref].append(tx)

    cls_counts: Counter[str] = Counter()
    base_counts: Counter[str] = Counter()
    ind_counts: Counter[str] = Counter()
    latencies_ms: list[float] = []
    evidence_rows: list[dict[str, Any]] = []

    prod_flagged = 0
    dir_split_flagged = 0
    credit_attenuated = 0

    for user_ref, user_txs in sorted(by_user.items()):
        user_txs.sort(key=lambda t: (t.timestamp_utc, str(t.tx_id)))
        recs = [_to_txn_record(t) for t in user_txs]

        for canon, rec in zip(user_txs, recs, strict=True):
            t0 = time.perf_counter()
            prior = [
                h
                for h in recs
                if is_causal_prior_transaction(
                    h, as_of_utc=rec.occurred_at, exclude_transaction_id=rec.id
                )
            ]
            snap = compute_baseline_snapshot(
                prior,
                as_of=rec.occurred_at,
                exclude_transaction_id=rec.id,
                window_days=DEFAULT_WINDOW_DAYS,
            )
            ctx = extract_anomaly_features(rec, prior, snap)
            res = detect_transaction_anomalies(rec, ctx)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            latencies_ms.append(elapsed_ms)

            cls_counts[res.status] += 1
            base_counts[res.baseline_quality] += 1
            for ind in res.indicators:
                ind_counts[ind.indicator_code] += 1

            is_prod_flagged = res.status in {"ANOMALOUS", "HIGHLY_ANOMALOUS"}
            if is_prod_flagged:
                prod_flagged += 1

            # Isolated side-by-side direction-split diagnostic (shadow report only)
            diag_status = res.status
            if is_prod_flagged and rec.direction in {"debit", "credit"}:
                dir_amounts = sorted(h.amount_minor for h in prior if h.direction == rec.direction)
                if len(dir_amounts) >= 2:
                    dir_median = _integer_median(dir_amounts)
                    if dir_median > 0 and Decimal(rec.amount_minor) < Decimal(dir_median) * Decimal("3.0"):
                        amt_weight = sum(
                            ind.weight for ind in res.indicators if ind.indicator_code == "ANOM-AMT-001"
                        )
                        if amt_weight > 0 and res.anomaly_score is not None:
                            adjusted = max(Decimal("0.00"), res.anomaly_score - Decimal(amt_weight))
                            if adjusted < Decimal("25.00"):
                                diag_status = "NORMAL"
                            elif adjusted < Decimal("60.00"):
                                diag_status = "ANOMALOUS"
                            if rec.direction == "credit" and diag_status == "NORMAL":
                                credit_attenuated += 1

            if diag_status in {"ANOMALOUS", "HIGHLY_ANOMALOUS"}:
                dir_split_flagged += 1

            evidence_rows.append(
                {
                    "tx_id": str(canon.tx_id),
                    "user_ref": user_ref,
                    "account_ref": canon.account_ref,
                    "timestamp_utc": canon.timestamp_utc.isoformat(),
                    "status": res.status,
                    "anomaly_score": str(res.anomaly_score) if res.anomaly_score is not None else None,
                    "baseline_quality": res.baseline_quality,
                    "direction_split_diagnostic_status": diag_status,
                    "indicators": [
                        {
                            "code": ind.indicator_code,
                            "category": ind.category,
                            "severity": ind.severity,
                            "weight": ind.weight,
                        }
                        for ind in res.indicators
                    ],
                    "limitations": res.limitations,
                }
            )

    coverage = (
        {
            "total_rows": load_summary.total_rows,
            "loaded_count": load_summary.loaded_count,
            "rejected_consent_count": load_summary.rejected_consent_count,
            "quarantined_malformed_count": load_summary.quarantined_malformed_count,
            "error_reasons": load_summary.error_reasons,
        }
        if load_summary is not None
        else {
            "total_rows": len(transactions),
            "loaded_count": len(transactions),
            "rejected_consent_count": 0,
            "quarantined_malformed_count": 0,
            "error_reasons": {},
        }
    )

    summary: dict[str, Any] = {
        "evaluation_mode": "read_only_shadow",
        "live_traffic_blocked": False,
        "model_version": MODEL_VERSION,
        "detection_method": DETECTION_METHOD,
        "unique_users": len(by_user),
        "data_coverage": coverage,
        "classification_distribution": dict(cls_counts),
        "baseline_readiness_distribution": dict(base_counts),
        "latency_ms": {
            "p50_ms": _percentile(latencies_ms, 50),
            "p95_ms": _percentile(latencies_ms, 95),
            "p99_ms": _percentile(latencies_ms, 99),
        },
        "direction_split_diagnostic": {
            "production_flagged_count": prod_flagged,
            "direction_split_flagged_count": dir_split_flagged,
            "credit_inflows_attenuated": credit_attenuated,
        },
        "top_indicator_codes": [
            {"indicator_code": code, "count": cnt}
            for code, cnt in ind_counts.most_common(15)
        ],
        "disclaimers": [
            "Read-only shadow evaluation on provided real-world anonymized data; no live traffic blocked.",
            "Behavioral anomalies are statistical deviations from personal baselines and never confirmed fraud.",
            "NORMAL is never guaranteed safe; user/analyst feedback is audited-only with zero auto-tuning.",
        ],
    }

    if out_dir is not None:
        write_shadow_reports(out_dir=out_dir, summary=summary, evidence_rows=evidence_rows)

    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="ARTHA Model 2 Read-Only Shadow Runner")
    parser.add_argument(
        "--input",
        default=os.getenv("SHADOW_INPUT_PATH", ""),
        help="Path to anonymized CSV, JSONL, or Parquet export.",
    )
    parser.add_argument(
        "--mapping",
        default=str(_SHADOW_ROOT / "mappings" / "generic_bank_csv.example.json"),
        help="Path to column-mapping JSON.",
    )
    parser.add_argument(
        "--out-dir",
        default=str(_SHADOW_ROOT / "outputs"),
        help="Directory for shadow reports.",
    )
    parser.add_argument(
        "--raw-ids",
        action="store_true",
        default=os.getenv("SHADOW_RAW_IDS", "true").lower() in {"1", "true", "yes"},
        help="Salted-hash raw identifiers at ingest (requires SHADOW_HASH_SALT).",
    )
    args = parser.parse_args()

    if not args.input:
        raise SystemExit("SHADOW_INPUT_PATH or --input is required.")

    txs, load_summary = load_real_transactions(
        Path(args.input),
        mapping_path=Path(args.mapping) if args.mapping else None,
        raw_ids_enabled=args.raw_ids,
    )
    summary = run_shadow_replay(txs, load_summary=load_summary, out_dir=Path(args.out_dir))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
