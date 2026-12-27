"""Stage 3 regression tests for synthetic benchmark reproducibility and isolation."""

from __future__ import annotations

import csv
import json
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
_DATASET_DIR = _REPO_ROOT / "datasets" / "anomaly_detection"
_RESULTS_DIR = _DATASET_DIR / "results"


def test_synthetic_dataset_manifest_and_strict_user_split_isolation() -> None:
    manifest_path = _DATASET_DIR / "manifest.json"
    csv_path = _DATASET_DIR / "model2_synthetic_transactions.csv"
    assert manifest_path.is_file()
    assert csv_path.is_file()

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["total_transactions"] >= 10_000
    assert manifest["seed"] == 42

    split_users: dict[str, set[str]] = {"train": set(), "validation": set(), "test": set()}
    row_count = 0
    with csv_path.open("r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            row_count += 1
            split_users[row["split"]].add(row["user_id"])

    assert row_count == manifest["total_transactions"]
    assert split_users["train"].isdisjoint(split_users["validation"])
    assert split_users["train"].isdisjoint(split_users["test"])
    assert split_users["validation"].isdisjoint(split_users["test"])


def test_benchmark_artifacts_and_production_detector_unchanged() -> None:
    summary_path = _RESULTS_DIR / "benchmark_summary.json"
    assert summary_path.is_file()
    summary = json.loads(summary_path.read_text(encoding="utf-8"))

    prod = summary["production_statistical_v1"]
    assert prod["model_version"] == "m2-1.0.0"
    assert prod["detection_method"] == "statistical_behavioral_v1"
    assert prod["metrics"]["f1"] > 0.75
    assert ( _RESULTS_DIR / "benchmark_comparison.csv" ).is_file()
    assert ( _RESULTS_DIR / "per_category_metrics.csv" ).is_file()
    assert ( _RESULTS_DIR / "error_analysis_fp_fn.csv" ).is_file()
    assert ( _RESULTS_DIR / "confusion_matrices.svg" ).is_file()
    assert ( _RESULTS_DIR / "model2_comparison_charts.svg" ).is_file()
