"""Reproducible ML baseline training, evaluation, and artefact persistence for Model 1."""

from __future__ import annotations

import json
import pickle
import time
from pathlib import Path
from typing import Any

import numpy as np
import sklearn
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    matthews_corrcoef,
    precision_score,
    recall_score,
)
from sklearn.model_selection import GroupShuffleSplit, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.svm import LinearSVC

FEATURE_SCHEMA_VERSION = "m1-feat-v1"
RANDOM_SEED = 42


def _load_jsonl_dedup(path: Path, key_field: str) -> list[dict[str, Any]]:
    seen: set[str] = set()
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            item = json.loads(line)
            key = str(item[key_field]).strip().lower()
            if key not in seen:
                seen.add(key)
                rows.append(item)
    return rows


def _compute_metrics(
    y_true: np.ndarray, y_pred: np.ndarray, y_prob: np.ndarray, latency_ms: float
) -> dict[str, Any]:
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
    fpr = float(fp / max(fp + tn, 1))
    fnr = float(fn / max(fn + tp, 1))
    return {
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "f1": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "mcc": round(float(matthews_corrcoef(y_true, y_pred)), 4),
        "pr_auc": round(float(average_precision_score(y_true, y_prob)), 4),
        "brier_score": round(float(brier_score_loss(y_true, y_prob)), 4),
        "fpr": round(fpr, 4),
        "fnr": round(fnr, 4),
        "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
        "mean_latency_ms": round(latency_ms, 4),
    }


def train_and_evaluate_all(
    *,
    dataset_dir: Path,
    artifact_dir: Path,
) -> dict[str, Any]:
    """Train and evaluate URL and Message baselines with deduplicated stratified hold-out splits."""
    url_rows = _load_jsonl_dedup(dataset_dir / "url_dataset.jsonl", "url")
    msg_rows = _load_jsonl_dedup(dataset_dir / "message_dataset.jsonl", "text")

    url_x = [r["url"] for r in url_rows]
    url_y = np.array([int(r["label"]) for r in url_rows])
    ux_train, ux_test, uy_train, uy_test = train_test_split(
        url_x, url_y, test_size=0.30, random_state=RANDOM_SEED, stratify=url_y
    )

    msg_x = [r["text"] for r in msg_rows]
    msg_y = np.array([int(r["label"]) for r in msg_rows])
    mx_train, mx_test, my_train, my_test = train_test_split(
        msg_x, msg_y, test_size=0.30, random_state=RANDOM_SEED, stratify=msg_y
    )

    url_models = {
        "url_logreg": Pipeline(
            [
                ("tfidf", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=1)),
                ("clf", LogisticRegression(C=2.0, max_iter=300, random_state=RANDOM_SEED)),
            ]
        ),
        "url_rf": Pipeline(
            [
                ("tfidf", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=1)),
                ("clf", RandomForestClassifier(n_estimators=100, random_state=RANDOM_SEED)),
            ]
        ),
    }

    msg_models = {
        "msg_logreg": Pipeline(
            [
                ("tfidf", TfidfVectorizer(ngram_range=(1, 2), min_df=1)),
                ("clf", LogisticRegression(C=2.0, max_iter=300, random_state=RANDOM_SEED)),
            ]
        ),
        "msg_linear_svm_calibrated": Pipeline(
            [
                ("tfidf", TfidfVectorizer(ngram_range=(1, 2), min_df=1)),
                (
                    "clf",
                    CalibratedClassifierCV(
                        LinearSVC(random_state=RANDOM_SEED), cv=3, method="sigmoid"
                    ),
                ),
            ]
        ),
    }

    url_results: dict[str, Any] = {}
    for name, pipe in url_models.items():
        pipe.fit(ux_train, uy_train)
        t0 = time.perf_counter()
        probs = pipe.predict_proba(ux_test)[:, 1]
        elapsed_ms = ((time.perf_counter() - t0) * 1000.0) / max(len(ux_test), 1)
        preds = (probs >= 0.5).astype(int)
        url_results[name] = _compute_metrics(uy_test, preds, probs, elapsed_ms)

    msg_results: dict[str, Any] = {}
    for name, pipe in msg_models.items():
        pipe.fit(mx_train, my_train)
        t0 = time.perf_counter()
        probs = pipe.predict_proba(mx_test)[:, 1]
        elapsed_ms = ((time.perf_counter() - t0) * 1000.0) / max(len(mx_test), 1)
        preds = (probs >= 0.5).astype(int)
        msg_results[name] = _compute_metrics(my_test, preds, probs, elapsed_ms)

    artifact_dir.mkdir(parents=True, exist_ok=True)
    with (artifact_dir / "url_logreg_v1.pkl").open("wb") as fh:
        pickle.dump(url_models["url_logreg"], fh)
    with (artifact_dir / "msg_logreg_v1.pkl").open("wb") as fh:
        pickle.dump(msg_models["msg_logreg"], fh)

    metadata = {
        "feature_schema_version": FEATURE_SCHEMA_VERSION,
        "random_seed": RANDOM_SEED,
        "package_versions": {
            "scikit_learn": sklearn.__version__,
            "numpy": np.__version__,
        },
        "datasets": {
            "url": {"total_dedup": len(url_rows), "train": len(ux_train), "test": len(ux_test)},
            "message": {"total_dedup": len(msg_rows), "train": len(mx_train), "test": len(mx_test)},
        },
        "evaluation": {
            "url": url_results,
            "message": msg_results,
        },
    }
    (artifact_dir / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return metadata


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[5]
    report = train_and_evaluate_all(
        dataset_dir=root / "datasets" / "scam_detection",
        artifact_dir=root / "backend" / ".artha_models" / "model_1",
    )
    print(json.dumps(report, indent=2))
