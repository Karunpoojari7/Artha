"""Stage 05 ML tests: deduplication, hold-out evaluation, artefact loading, and failure handling."""

from __future__ import annotations

from pathlib import Path

from app.modules.artha_scam_detection.ml.train_and_eval import (
    FEATURE_SCHEMA_VERSION,
    RANDOM_SEED,
    train_and_evaluate_all,
)
from app.modules.artha_scam_detection.ml_classifier import load_model_artifact


def test_train_and_eval_produces_reproducible_metrics_and_artefacts(tmp_path: Path):
    repo_root = Path(__file__).resolve().parents[1]
    report = train_and_evaluate_all(
        dataset_dir=repo_root / "datasets" / "scam_detection",
        artifact_dir=tmp_path / "model_1",
    )
    assert report["feature_schema_version"] == FEATURE_SCHEMA_VERSION
    assert report["random_seed"] == RANDOM_SEED
    assert report["datasets"]["url"]["total_dedup"] == 40
    assert report["datasets"]["message"]["total_dedup"] == 32
    assert "url_logreg" in report["evaluation"]["url"]
    assert "url_rf" in report["evaluation"]["url"]
    assert "msg_logreg" in report["evaluation"]["message"]
    assert "msg_linear_svm_calibrated" in report["evaluation"]["message"]

    # Verify saved artefacts load cleanly
    url_pipe = load_model_artifact(tmp_path / "model_1" / "url_logreg_v1.pkl")
    msg_pipe = load_model_artifact(tmp_path / "model_1" / "msg_logreg_v1.pkl")
    assert url_pipe is not None
    assert msg_pipe is not None


def test_load_model_artifact_handles_corrupt_or_missing_safely(tmp_path: Path):
    assert load_model_artifact(tmp_path / "missing.pkl") is None
    corrupt = tmp_path / "corrupt.pkl"
    corrupt.write_bytes(b"not-a-valid-pickle")
    assert load_model_artifact(corrupt) is None
