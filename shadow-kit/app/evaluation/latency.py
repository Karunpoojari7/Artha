"""Latency and throughput metrics for Shadow Kit evaluations."""

from __future__ import annotations

import numpy as np

from app.engine.causal_replay import ReplayItem


def compute_latency_metrics(items: list[ReplayItem]) -> dict[str, float]:
    if not items:
        return {
            "avg_ms": 0.0,
            "median_ms": 0.0,
            "p50_ms": 0.0,
            "p95_ms": 0.0,
            "p99_ms": 0.0,
            "throughput_tx_per_sec": 0.0,
        }
    arr = np.array([item.latency_ms for item in items], dtype=float)
    total_sec = float(np.sum(arr)) / 1000.0
    return {
        "avg_ms": round(float(np.mean(arr)), 4),
        "median_ms": round(float(np.median(arr)), 4),
        "p50_ms": round(float(np.percentile(arr, 50)), 4),
        "p95_ms": round(float(np.percentile(arr, 95)), 4),
        "p99_ms": round(float(np.percentile(arr, 99)), 4),
        "throughput_tx_per_sec": round(len(items) / total_sec, 2) if total_sec > 0 else 0.0,
    }
