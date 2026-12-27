"""Model 2 Stage 3 Evaluation & Experimental Isolation Forest Benchmark.

Evaluates the production `statistical_behavioral_v1` detector against an isolated
experimental Isolation Forest baseline on the synthetic benchmark dataset.
Does NOT modify production serving or wire Isolation Forest into production.
"""

from __future__ import annotations

import csv
import json
import math
import sys
import time
import uuid
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler

_REPO_ROOT = Path(__file__).resolve().parents[1]
for _p in (str(_REPO_ROOT), str(_REPO_ROOT / "backend")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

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
    AnomalyFeatureContext,
    extract_anomaly_features,
)

from intelligence.features import TxnRecord

DATASET_PATH = _REPO_ROOT / "datasets" / "anomaly_detection" / "model2_synthetic_transactions.csv"
RESULTS_DIR = _REPO_ROOT / "datasets" / "anomaly_detection" / "results"


def _load_records_by_split() -> dict[str, dict[str, list[tuple[TxnRecord, dict[str, str]]]]]:
    splits: dict[str, dict[str, list[tuple[TxnRecord, dict[str, str]]]]] = {
        "train": defaultdict(list),
        "validation": defaultdict(list),
        "test": defaultdict(list),
    }
    with DATASET_PATH.open("r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            rec = TxnRecord(
                id=uuid.UUID(row["transaction_id"]),
                amount_minor=int(row["amount_minor"]),
                direction=row["direction"],
                transaction_type=row["transaction_type"],
                counterparty=row["counterparty"],
                occurred_at=datetime.fromisoformat(row["occurred_at"]),
            )
            splits[row["split"]][row["user_id"]].append((rec, row))

    for split_users in splits.values():
        for user_id in split_users:
            user_users = split_users[user_id]
            user_users.sort(key=lambda item: (item[0].occurred_at, str(item[0].id)))
    return splits


def _ctx_to_iforest_vector(ctx: AnomalyFeatureContext) -> list[float]:
    b = ctx.base_features
    return [
        math.log1p(b.target_amount_minor),
        float(b.amount_to_median_ratio),
        float(ctx.robust_mad_zscore),
        float(ctx.amount_to_p90_ratio),
        float(b.tx_count_15m),
        float(b.tx_count_1h),
        float(ctx.daily_velocity_ratio),
        1.0 if b.new_counterparty_flag else 0.0,
        1.0 if ctx.channel_is_unseen else 0.0,
        1.0 if ctx.is_unusual_personal_hour else 0.0,
        1.0 if b.rapid_pass_through_flag else 0.0,
    ]


def _compute_binary_metrics(y_true: list[int], y_pred: list[int]) -> dict[str, float | int]:
    tp = sum(1 for t, p in zip(y_true, y_pred, strict=True) if t == 1 and p == 1)
    fp = sum(1 for t, p in zip(y_true, y_pred, strict=True) if t == 0 and p == 1)
    tn = sum(1 for t, p in zip(y_true, y_pred, strict=True) if t == 0 and p == 0)
    fn = sum(1 for t, p in zip(y_true, y_pred, strict=True) if t == 1 and p == 0)

    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    fpr = fp / (fp + tn) if (fp + tn) else 0.0
    fnr = fn / (fn + tp) if (fn + tp) else 0.0
    return {
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "fpr": round(fpr, 4),
        "fnr": round(fnr, 4),
    }


def _latency_stats(latencies_ms: list[float]) -> dict[str, float]:
    arr = np.array(latencies_ms, dtype=float)
    return {
        "p50_ms": round(float(np.percentile(arr, 50)), 4),
        "p95_ms": round(float(np.percentile(arr, 95)), 4),
        "p99_ms": round(float(np.percentile(arr, 99)), 4),
    }


def _render_confusion_svg(
    stat_m: dict[str, float | int],
    if_m: dict[str, float | int],
    out_path: Path,
) -> None:
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="820" height="320" viewBox="0 0 820 320">
  <rect width="820" height="320" fill="#F8FAFC"/>
  <text x="410" y="32" text-anchor="middle" font-family="Inter, Arial, sans-serif" font-size="18" font-weight="700" fill="#0B1B3B">
    Model 2 Synthetic Held-Out Test Confusion Matrices (n={int(stat_m['tp']) + int(stat_m['fp']) + int(stat_m['tn']) + int(stat_m['fn'])})
  </text>
  <!-- Production Statistical Detector -->
  <text x="210" y="68" text-anchor="middle" font-family="Inter, Arial, sans-serif" font-size="14" font-weight="600" fill="#0A58CA">
    Production: {DETECTION_METHOD} ({MODEL_VERSION})
  </text>
  <rect x="90" y="88" width="115" height="80" fill="#DCFCE7" stroke="#CBD5E1"/>
  <rect x="205" y="88" width="115" height="80" fill="#FEE2E2" stroke="#CBD5E1"/>
  <rect x="90" y="168" width="115" height="80" fill="#FEF3C7" stroke="#CBD5E1"/>
  <rect x="205" y="168" width="115" height="80" fill="#DBEAFE" stroke="#CBD5E1"/>
  <text x="147" y="124" text-anchor="middle" font-family="Inter, Arial" font-size="12" fill="#475569">TN</text>
  <text x="147" y="148" text-anchor="middle" font-family="Inter, Arial" font-size="20" font-weight="700" fill="#0B1B3B">{stat_m['tn']}</text>
  <text x="262" y="124" text-anchor="middle" font-family="Inter, Arial" font-size="12" fill="#475569">FP</text>
  <text x="262" y="148" text-anchor="middle" font-family="Inter, Arial" font-size="20" font-weight="700" fill="#B91C1C">{stat_m['fp']}</text>
  <text x="147" y="204" text-anchor="middle" font-family="Inter, Arial" font-size="12" fill="#475569">FN</text>
  <text x="147" y="228" text-anchor="middle" font-family="Inter, Arial" font-size="20" font-weight="700" fill="#B45309">{stat_m['fn']}</text>
  <text x="262" y="204" text-anchor="middle" font-family="Inter, Arial" font-size="12" fill="#475569">TP</text>
  <text x="262" y="228" text-anchor="middle" font-family="Inter, Arial" font-size="20" font-weight="700" fill="#0A58CA">{stat_m['tp']}</text>
  <text x="205" y="275" text-anchor="middle" font-family="Inter, Arial" font-size="12" fill="#334155">
    P={stat_m['precision']:.3f}  R={stat_m['recall']:.3f}  F1={stat_m['f1']:.3f}
  </text>

  <!-- Experimental Isolation Forest -->
  <text x="610" y="68" text-anchor="middle" font-family="Inter, Arial, sans-serif" font-size="14" font-weight="600" fill="#334155">
    Experimental: Isolation Forest (Isolated)
  </text>
  <rect x="490" y="88" width="115" height="80" fill="#DCFCE7" stroke="#CBD5E1"/>
  <rect x="605" y="88" width="115" height="80" fill="#FEE2E2" stroke="#CBD5E1"/>
  <rect x="490" y="168" width="115" height="80" fill="#FEF3C7" stroke="#CBD5E1"/>
  <rect x="605" y="168" width="115" height="80" fill="#DBEAFE" stroke="#CBD5E1"/>
  <text x="547" y="124" text-anchor="middle" font-family="Inter, Arial" font-size="12" fill="#475569">TN</text>
  <text x="547" y="148" text-anchor="middle" font-family="Inter, Arial" font-size="20" font-weight="700" fill="#0B1B3B">{if_m['tn']}</text>
  <text x="662" y="124" text-anchor="middle" font-family="Inter, Arial" font-size="12" fill="#475569">FP</text>
  <text x="662" y="148" text-anchor="middle" font-family="Inter, Arial" font-size="20" font-weight="700" fill="#B91C1C">{if_m['fp']}</text>
  <text x="547" y="204" text-anchor="middle" font-family="Inter, Arial" font-size="12" fill="#475569">FN</text>
  <text x="547" y="228" text-anchor="middle" font-family="Inter, Arial" font-size="20" font-weight="700" fill="#B45309">{if_m['fn']}</text>
  <text x="662" y="204" text-anchor="middle" font-family="Inter, Arial" font-size="12" fill="#475569">TP</text>
  <text x="662" y="228" text-anchor="middle" font-family="Inter, Arial" font-size="20" font-weight="700" fill="#0A58CA">{if_m['tp']}</text>
  <text x="605" y="275" text-anchor="middle" font-family="Inter, Arial" font-size="12" fill="#334155">
    P={if_m['precision']:.3f}  R={if_m['recall']:.3f}  F1={if_m['f1']:.3f}
  </text>
</svg>"""
    out_path.write_text(svg, encoding="utf-8")


def _render_comparison_svg(
    stat_m: dict[str, float | int],
    if_m: dict[str, float | int],
    stat_lat: dict[str, float],
    if_lat: dict[str, float],
    out_path: Path,
) -> None:
    metrics = [
        ("Precision", float(stat_m["precision"]), float(if_m["precision"])),
        ("Recall", float(stat_m["recall"]), float(if_m["recall"])),
        ("F1 Score", float(stat_m["f1"]), float(if_m["f1"])),
        ("FPR", float(stat_m["fpr"]), float(if_m["fpr"])),
        ("FNR", float(stat_m["fnr"]), float(if_m["fnr"])),
    ]
    bars = []
    for idx, (label, s_val, i_val) in enumerate(metrics):
        x0 = 80 + idx * 140
        s_h = int(s_val * 180)
        i_h = int(i_val * 180)
        bars.append(
            f'<rect x="{x0}" y="{240 - s_h}" width="38" height="{s_h}" fill="#0A58CA" rx="3"/>'
            f'<text x="{x0 + 19}" y="{234 - s_h}" text-anchor="middle" font-size="11" fill="#0B1B3B">{s_val:.3f}</text>'
            f'<rect x="{x0 + 44}" y="{240 - i_h}" width="38" height="{i_h}" fill="#64748B" rx="3"/>'
            f'<text x="{x0 + 63}" y="{234 - i_h}" text-anchor="middle" font-size="11" fill="#334155">{i_val:.3f}</text>'
            f'<text x="{x0 + 41}" y="262" text-anchor="middle" font-size="12" fill="#0B1B3B">{label}</text>'
        )
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="820" height="330" viewBox="0 0 820 330">
  <rect width="820" height="330" fill="#F8FAFC"/>
  <text x="410" y="28" text-anchor="middle" font-family="Inter, Arial, sans-serif" font-size="16" font-weight="700" fill="#0B1B3B">
    Model 2 Benchmark Comparison: Production Statistical vs. Experimental Isolation Forest
  </text>
  <rect x="220" y="38" width="12" height="12" fill="#0A58CA"/>
  <text x="238" y="48" font-family="Inter, Arial" font-size="12" fill="#0B1B3B">Production ({DETECTION_METHOD}) [p95={stat_lat['p95_ms']}ms]</text>
  <rect x="500" y="38" width="12" height="12" fill="#64748B"/>
  <text x="518" y="48" font-family="Inter, Arial" font-size="12" fill="#334155">Experimental IForest [p95={if_lat['p95_ms']}ms]</text>
  <line x1="60" y1="240" x2="770" y2="240" stroke="#94A3B8" stroke-width="1"/>
  {''.join(bars)}
  <text x="410" y="305" text-anchor="middle" font-family="Inter, Arial" font-size="11" fill="#64748B">
    Synthetic held-out evaluation only; experimental IForest is not wired into production.
  </text>
</svg>"""
    out_path.write_text(svg, encoding="utf-8")


def run_benchmark() -> dict[str, object]:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    splits = _load_records_by_split()

    def build_contexts(
        split_name: str,
    ) -> tuple[list[tuple[TxnRecord, dict[str, str], AnomalyFeatureContext]], list[float]]:
        items = []
        latencies: list[float] = []
        for user_id, user_rows in splits[split_name].items():
            _ = user_id
            all_user_recs = [rec for rec, _ in user_rows]
            for rec, raw in user_rows:
                t0 = time.perf_counter()
                prior = [
                    h
                    for h in all_user_recs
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
                latencies.append((time.perf_counter() - t0) * 1000.0)
                items.append((rec, raw, ctx))
        return items, latencies

    train_items, _ = build_contexts("train")
    val_items, _ = build_contexts("validation")
    test_items, test_feat_lat = build_contexts("test")

    # 1. Production statistical_behavioral_v1 evaluation on held-out test
    stat_y_true: list[int] = []
    stat_y_pred: list[int] = []
    stat_status_dist: Counter[str] = Counter()
    stat_latencies: list[float] = []
    cat_hits: Counter[str] = Counter()
    cat_totals: Counter[str] = Counter()
    error_rows: list[dict[str, object]] = []

    for (rec, raw, ctx), feat_ms in zip(test_items, test_feat_lat, strict=True):
        t0 = time.perf_counter()
        res = detect_transaction_anomalies(rec, ctx)
        det_ms = (time.perf_counter() - t0) * 1000.0
        stat_latencies.append(feat_ms + det_ms)

        stat_status_dist[res.status] += 1
        y_t = int(raw["ground_truth_label"])
        y_p = 1 if res.status in {"ANOMALOUS", "HIGHLY_ANOMALOUS"} else 0
        stat_y_true.append(y_t)
        stat_y_pred.append(y_p)

        exp_cat = raw["expected_category"]
        if y_t == 1 and exp_cat != "none":
            cat_totals[exp_cat] += 1
            if exp_cat in {ind.category for ind in res.indicators}:
                cat_hits[exp_cat] += 1

        if y_t != y_p:
            error_rows.append(
                {
                    "transaction_id": raw["transaction_id"],
                    "user_id": raw["user_id"],
                    "scenario_tag": raw["scenario_tag"],
                    "expected_category": exp_cat,
                    "ground_truth_label": y_t,
                    "predicted_status": res.status,
                    "anomaly_score": str(res.anomaly_score) if res.anomaly_score is not None else "",
                    "error_type": "FP" if y_p == 1 else "FN",
                    "indicator_codes": ";".join(ind.indicator_code for ind in res.indicators),
                }
            )

    stat_metrics = _compute_binary_metrics(stat_y_true, stat_y_pred)
    stat_lat_summary = _latency_stats(stat_latencies)
    insufficient_count = stat_status_dist["INSUFFICIENT_DATA"]
    insufficient_rate = round(insufficient_count / len(test_items), 4)

    # 2. Experimental Isolation Forest (fit on train, tune threshold on val, evaluate on test)
    x_train = np.array(
        [
            _ctx_to_iforest_vector(ctx)
            for _, _, ctx in train_items
            if ctx.baseline.baseline_status != "INSUFFICIENT_DATA"
        ],
        dtype=float,
    )
    scaler = StandardScaler()
    x_train_scaled = scaler.fit_transform(x_train)
    iforest = IsolationForest(n_estimators=150, contamination=0.08, random_state=42)
    iforest.fit(x_train_scaled)

    # Tune threshold on validation split only
    val_sufficient = [
        (raw, ctx)
        for _, raw, ctx in val_items
        if ctx.baseline.baseline_status != "INSUFFICIENT_DATA"
    ]
    x_val = scaler.transform(np.array([_ctx_to_iforest_vector(ctx) for _, ctx in val_sufficient]))
    val_scores = -iforest.decision_function(x_val)
    val_y_true = [int(raw["ground_truth_label"]) for raw, _ in val_sufficient]

    best_thresh = 0.0
    best_val_f1 = -1.0
    for q in np.linspace(0.75, 0.96, 22):
        thresh = float(np.quantile(val_scores, q))
        preds = [1 if s >= thresh else 0 for s in val_scores]
        m = _compute_binary_metrics(val_y_true, preds)
        if float(m["f1"]) > best_val_f1:
            best_val_f1 = float(m["f1"])
            best_thresh = thresh

    # Evaluate Isolation Forest on untouched test split
    if_y_true: list[int] = []
    if_y_pred: list[int] = []
    if_latencies: list[float] = []
    for (_, raw, ctx), feat_ms in zip(test_items, test_feat_lat, strict=True):
        if_y_true.append(int(raw["ground_truth_label"]))
        if ctx.baseline.baseline_status == "INSUFFICIENT_DATA":
            if_y_pred.append(0)
            if_latencies.append(feat_ms)
            continue
        t0 = time.perf_counter()
        vec = scaler.transform(np.array([_ctx_to_iforest_vector(ctx)], dtype=float))
        score = float(-iforest.decision_function(vec)[0])
        if_latencies.append(feat_ms + (time.perf_counter() - t0) * 1000.0)
        if_y_pred.append(1 if score >= best_thresh else 0)

    if_metrics = _compute_binary_metrics(if_y_true, if_y_pred)
    if_lat_summary = _latency_stats(if_latencies)

    per_category = []
    for cat in sorted(cat_totals.keys()):
        tot = cat_totals[cat]
        hit = cat_hits[cat]
        per_category.append(
            {
                "category": cat,
                "expected_count": tot,
                "detected_count": hit,
                "category_recall": round(hit / tot, 4) if tot else 0.0,
            }
        )

    # Save CSVs, JSON, and SVG charts
    with (RESULTS_DIR / "benchmark_comparison.csv").open("w", newline="", encoding="utf-8") as f:
        fields = [
            "model",
            "tp",
            "fp",
            "tn",
            "fn",
            "precision",
            "recall",
            "f1",
            "fpr",
            "fnr",
            "p50_ms",
            "p95_ms",
            "p99_ms",
        ]
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerow(
            {"model": f"{DETECTION_METHOD} ({MODEL_VERSION})", **stat_metrics, **stat_lat_summary}
        )
        writer.writerow(
            {"model": "experimental_iforest_isolated", **if_metrics, **if_lat_summary}
        )

    with (RESULTS_DIR / "per_category_metrics.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f, fieldnames=["category", "expected_count", "detected_count", "category_recall"]
        )
        writer.writeheader()
        writer.writerows(per_category)

    with (RESULTS_DIR / "error_analysis_fp_fn.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "transaction_id",
                "user_id",
                "scenario_tag",
                "expected_category",
                "ground_truth_label",
                "predicted_status",
                "anomaly_score",
                "error_type",
                "indicator_codes",
            ],
        )
        writer.writeheader()
        writer.writerows(error_rows)

    _render_confusion_svg(stat_metrics, if_metrics, RESULTS_DIR / "confusion_matrices.svg")
    _render_comparison_svg(
        stat_metrics,
        if_metrics,
        stat_lat_summary,
        if_lat_summary,
        RESULTS_DIR / "model2_comparison_charts.svg",
    )

    summary = {
        "evaluation_note": (
            "Synthetic benchmark evaluation on held-out test split (30 users). "
            "Experimental Isolation Forest is isolated and NOT wired into production."
        ),
        "test_transaction_count": len(test_items),
        "insufficient_data_count": insufficient_count,
        "insufficient_data_rate": insufficient_rate,
        "production_statistical_v1": {
            "model_version": MODEL_VERSION,
            "detection_method": DETECTION_METHOD,
            "classification_distribution": dict(stat_status_dist),
            "metrics": stat_metrics,
            "latency": stat_lat_summary,
            "per_category_recall": per_category,
            "error_count": len(error_rows),
        },
        "experimental_isolation_forest": {
            "train_samples": int(x_train.shape[0]),
            "val_tuned_threshold": round(best_thresh, 6),
            "val_best_f1": round(best_val_f1, 4),
            "metrics": if_metrics,
            "latency": if_lat_summary,
        },
    }
    (RESULTS_DIR / "benchmark_summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    return summary


if __name__ == "__main__":
    out = run_benchmark()
    print(json.dumps(out, indent=2))
