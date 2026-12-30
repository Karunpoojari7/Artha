"""Pseudonymized JSONL evidence bundle builder."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from app.engine.causal_replay import CausalReplayResult


def write_evidence_bundle(
    eval_dir: Path,
    replay: CausalReplayResult,
    *,
    evaluated_at: datetime | None = None,
) -> Path:
    eval_dir.mkdir(parents=True, exist_ok=True)
    ts_iso = (evaluated_at or datetime.now(UTC)).isoformat()
    bundle_path = eval_dir / "evidence_bundle.jsonl"

    with bundle_path.open("w", encoding="utf-8") as f:
        for item in replay.items:
            out = item.output
            record = {
                "evaluation_id": replay.evaluation_id,
                "customer_ref": out.customer_ref,
                "account_ref": out.account_ref,
                "tx_ref": out.tx_ref,
                "occurred_at": out.occurred_at_iso,
                "direction": out.direction,
                "classification": out.status,
                "anomaly_score": str(out.anomaly_score) if out.anomaly_score is not None else None,
                "detector": out.detection_method,
                "detector_version": out.model_version,
                "baseline_state": out.baseline_quality,
                "indicator_codes": list(out.indicator_codes),
                "explanation": out.explanation,
                "limitations": list(out.limitations),
                "evaluated_at": ts_iso,
            }
            f.write(json.dumps(record, sort_keys=True) + "\n")

    return bundle_path
