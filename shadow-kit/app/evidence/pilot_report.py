"""Technical and executive bank pilot brief generator."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def write_bank_pilot_brief(eval_dir: Path, summary: dict[str, Any]) -> Path:
    cov = summary["coverage"]
    cls_dist = cov["classification_distribution"]
    base_dist = cov["baseline_readiness_distribution"]
    alerts = summary["alert_volume"]
    lat = summary["latency"]
    diag = summary["direction_diagnostics"]

    top_ind_lines = "\n".join(
        f"- `{item['indicator_code']}`: {item['count']}"
        for item in alerts.get("top_indicators", [])[:10]
    ) or "- None triggered"

    brief = f"""# ARTHA Zero-Downtime Shadow Kit — Bank Pilot Brief

> **Read-only shadow evaluation; no live traffic blocked.**
> Behavioral anomalies are statistical deviations from personal baselines and **never** represent confirmed fraud. `NORMAL` is **never** guaranteed safe.

## 1. Evaluation Metadata
- **Evaluation ID:** `{summary['evaluation_id']}`
- **Organization ID:** `{summary['organization_id']}`
- **Detector / Version:** `{summary['detector']}` (`{summary['model_version']}`)
- **Dataset Fingerprint (SHA-256):** `{summary['dataset_sha256']}`
- **Evaluated At (UTC):** `{summary['evaluated_at']}`

## 2. Coverage & Baseline Readiness
- **Transactions Evaluated:** `{cov['transactions_evaluated']}` (Scored: `{cov['transactions_scored']}`, Coverage: `{cov['analyzed_coverage_pct']}%`)
- **Skipped/Malformed:** `{cov['transactions_skipped_malformed']}` | **Duplicates Dropped:** `{cov['transactions_duplicate_dropped']}`
- **Baseline Readiness:** `READY`: `{base_dist['READY']}` | `BUILDING`: `{base_dist['BUILDING']}` | `INSUFFICIENT_DATA`: `{base_dist['INSUFFICIENT_DATA']}` | `STALE`: `{base_dist['STALE']}`
- **Classifications:** `NORMAL`: `{cls_dist['NORMAL']}` | `ANOMALOUS`: `{cls_dist['ANOMALOUS']}` | `HIGHLY_ANOMALOUS`: `{cls_dist['HIGHLY_ANOMALOUS']}` | `INSUFFICIENT_DATA`: `{cls_dist['INSUFFICIENT_DATA']}`

## 3. Alert Volume & Latency
- **Flagged Total:** `{alerts['total_flagged']}` (`{alerts['alert_percentage']}%` of evaluated; avg `{alerts['avg_alerts_per_customer']}` per customer)
- **By Direction:** `{alerts['by_direction']}`
- **Latency (ms):** `p50={lat['p50_ms']}` | `p95={lat['p95_ms']}` | `p99={lat['p99_ms']}` | **Throughput:** `{lat['throughput_tx_per_sec']} tx/s`

## 4. Isolated Direction-Split Diagnostics (Supporting Analysis Only)
- **Debit Count / Median / P90 (minor units):** `{diag['debit_count']}` / `{diag['debit_median_minor']}` / `{diag['debit_p90_minor']}`
- **Credit Count / Median / P90 (minor units):** `{diag['credit_count']}` / `{diag['credit_median_minor']}` / `{diag['credit_p90_minor']}`
- **Note:** {diag['diagnostic_note']}

## 5. Top Triggered Indicators
{top_ind_lines}
"""
    brief_path = eval_dir / "bank_pilot_brief.md"
    brief_path.write_text(brief, encoding="utf-8")
    return brief_path
