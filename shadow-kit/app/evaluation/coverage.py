"""Baseline readiness and detection coverage metrics."""

from __future__ import annotations

from collections import Counter

from app.engine.causal_replay import ReplayItem


def compute_coverage_metrics(
    items: list[ReplayItem],
    *,
    skipped_or_malformed: int = 0,
    duplicate_count: int = 0,
) -> dict[str, object]:
    baseline_dist: Counter[str] = Counter()
    classification_dist: Counter[str] = Counter()
    for item in items:
        baseline_dist[item.output.baseline_quality] += 1
        classification_dist[item.output.status] += 1

    evaluated = len(items)
    insufficient = classification_dist["INSUFFICIENT_DATA"]
    unavailable = classification_dist["ANALYSIS_UNAVAILABLE"]
    scored = evaluated - insufficient - unavailable
    total_seen = evaluated + skipped_or_malformed

    return {
        "transactions_evaluated": evaluated,
        "transactions_scored": scored,
        "transactions_skipped_malformed": skipped_or_malformed,
        "transactions_duplicate_dropped": duplicate_count,
        "insufficient_data_outcomes": insufficient,
        "unavailable_outcomes": unavailable,
        "analyzed_coverage_pct": round((scored / total_seen) * 100.0, 2) if total_seen else 0.0,
        "baseline_readiness_distribution": {
            "READY": baseline_dist["READY"],
            "BUILDING": baseline_dist["BUILDING"],
            "INSUFFICIENT_DATA": baseline_dist["INSUFFICIENT_DATA"],
            "STALE": baseline_dist["STALE"],
        },
        "classification_distribution": {
            "NORMAL": classification_dist["NORMAL"],
            "ANOMALOUS": classification_dist["ANOMALOUS"],
            "HIGHLY_ANOMALOUS": classification_dist["HIGHLY_ANOMALOUS"],
            "INSUFFICIENT_DATA": insufficient,
            "ANALYSIS_UNAVAILABLE": unavailable,
        },
    }
