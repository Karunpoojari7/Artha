"""Out-of-band shadow report generator (executive JSON, pseudonymized JSONL, CISO brief)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def write_shadow_reports(
    *,
    out_dir: Path,
    summary: dict[str, Any],
    evidence_rows: list[dict[str, Any]],
) -> dict[str, Path]:
    """Write executive_summary.json, evidence_bundle.jsonl, and bank_pilot_brief.md."""
    out_dir.mkdir(parents=True, exist_ok=True)

    summary_path = out_dir / "executive_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    bundle_path = out_dir / "evidence_bundle.jsonl"
    with bundle_path.open("w", encoding="utf-8") as f:
        for row in evidence_rows:
            f.write(json.dumps(row) + "\n")

    cls_dist = summary.get("classification_distribution", {})
    base_dist = summary.get("baseline_readiness_distribution", {})
    lat = summary.get("latency_ms", {})
    dir_diag = summary.get("direction_split_diagnostic", {})
    top_inds = summary.get("top_indicator_codes", [])
    cov = summary.get("data_coverage", {})

    top_lines = "\n".join(
        f"- `{item['indicator_code']}`: {item['count']}" for item in top_inds[:10]
    ) or "- None triggered"

    brief_md = f"""# ARTHA Model 2 — Out-of-Band Shadow Evaluation Brief

> **Evaluation Scope:** Read-only shadow evaluation on provided real-world anonymized data; no live traffic blocked.
> **Non-Fraud & Uncertainty Notice:** Behavioural anomalies are statistical deviations from personal baselines and **never** represent confirmed fraud. `NORMAL` is **never** guaranteed safe. Analyst/user feedback is audited-only with zero auto-tuning.

---

## 1. Execution & Data Coverage Summary
- **Production Model Evaluated:** `{summary.get('model_version')}` (`{summary.get('detection_method')}`)
- **Total Input Rows:** `{cov.get('total_rows', 0)}`
- **Valid Consented Rows Replayed:** `{cov.get('loaded_count', 0)}`
- **Rejected (Consent Missing/Revoked):** `{cov.get('rejected_consent_count', 0)}`
- **Quarantined (Malformed):** `{cov.get('quarantined_malformed_count', 0)}`
- **Isolated Pseudonymous Users:** `{summary.get('unique_users', 0)}`

---

## 2. Model 2 Classification & Baseline Readiness
- **Classifications:** `NORMAL`: `{cls_dist.get('NORMAL', 0)}` | `ANOMALOUS`: `{cls_dist.get('ANOMALOUS', 0)}` | `HIGHLY_ANOMALOUS`: `{cls_dist.get('HIGHLY_ANOMALOUS', 0)}` | `INSUFFICIENT_DATA`: `{cls_dist.get('INSUFFICIENT_DATA', 0)}`
- **Baseline Readiness:** `READY`: `{base_dist.get('READY', 0)}` | `BUILDING`: `{base_dist.get('BUILDING', 0)}` | `INSUFFICIENT_DATA`: `{base_dist.get('INSUFFICIENT_DATA', 0)}` | `STALE`: `{base_dist.get('STALE', 0)}`
- **Latency (ms):** `p50 = {lat.get('p50_ms', 0.0)}` | `p95 = {lat.get('p95_ms', 0.0)}` | `p99 = {lat.get('p99_ms', 0.0)}`

---

## 3. Isolated Direction-Split Diagnostic (Shadow-Only Comparison)
- **Production `m2-1.0.0` Flagged (`ANOMALOUS` + `HIGHLY_ANOMALOUS`):** `{dir_diag.get('production_flagged_count', 0)}`
- **Direction-Split Diagnostic Flagged (Debit vs. Credit Median):** `{dir_diag.get('direction_split_flagged_count', 0)}`
- **Credit Inflow Alerts Attenuated in Diagnostic:** `{dir_diag.get('credit_inflows_attenuated', 0)}`
*(Diagnostic only; production `m2-1.0.0` scoring was not modified.)*

---

## 4. Top Triggered Behavioural Indicators
{top_lines}
"""
    brief_path = out_dir / "bank_pilot_brief.md"
    brief_path.write_text(brief_md, encoding="utf-8")

    return {
        "executive_summary": summary_path,
        "evidence_bundle": bundle_path,
        "bank_pilot_brief": brief_path,
    }
