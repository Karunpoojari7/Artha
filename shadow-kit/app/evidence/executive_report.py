"""Deterministic executive_summary.json builder."""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.engine.causal_replay import CausalReplayResult
from app.engine.direction_diagnostics import DirectionDiagnosticsSummary
from app.evaluation.alert_volume import compute_alert_volume_metrics
from app.evaluation.coverage import compute_coverage_metrics
from app.evaluation.latency import compute_latency_metrics


def build_and_write_executive_summary(
    eval_dir: Path,
    replay: CausalReplayResult,
    *,
    diagnostics: DirectionDiagnosticsSummary,
    dataset_sha256: str,
    skipped_or_malformed: int = 0,
    duplicate_count: int = 0,
    evaluated_at: datetime | None = None,
) -> tuple[Path, dict[str, Any]]:
    eval_dir.mkdir(parents=True, exist_ok=True)
    ts_iso = (evaluated_at or datetime.now(UTC)).isoformat()

    coverage = compute_coverage_metrics(
        replay.items,
        skipped_or_malformed=skipped_or_malformed,
        duplicate_count=duplicate_count,
    )
    latency = compute_latency_metrics(replay.items)
    alerts = compute_alert_volume_metrics(
        replay.items,
        unique_customers=replay.unique_customers,
    )

    summary: dict[str, Any] = {
        "evaluation_id": replay.evaluation_id,
        "organization_id": replay.organization_id,
        "evaluated_at": ts_iso,
        "evaluation_mode": "read_only_shadow",
        "live_traffic_blocked": False,
        "detector": "statistical_behavioral_v1",
        "model_version": "m2-1.0.0",
        "baseline_version": "m2-base-1.0",
        "dataset_sha256": dataset_sha256,
        "unique_customers": replay.unique_customers,
        "unique_accounts": replay.unique_accounts,
        "coverage": coverage,
        "alert_volume": alerts,
        "latency": latency,
        "direction_diagnostics": asdict(diagnostics),
        "disclaimers": [
            "Read-only shadow evaluation; no live traffic blocked or core ledger modified.",
            "Behavioral anomalies are statistical deviations and never represent confirmed fraud.",
            "NORMAL is never guaranteed safe; accuracy is not claimed without ground-truth labels.",
        ],
    }

    summary_path = eval_dir / "executive_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8")
    return summary_path, summary
