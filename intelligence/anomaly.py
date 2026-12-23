"""Baseline Isolation Forest anomaly detection separated into training and inference."""

import hashlib
import math
import pickle
import random
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler

from intelligence.features import FEATURE_SCHEMA_VERSION, FeatureVector

MODEL_NAME = "artha_iforest_baseline"
DEFAULT_MODEL_VERSION = "iforest-0.1.0"
MIN_TRAINING_SAMPLES = 20


@dataclass(frozen=True)
class TrainedModelArtifact:
    model_name: str
    model_version: str
    feature_schema_version: str
    algorithm: str
    training_source: str
    training_sample_count: int
    random_seed: int
    artifact_bytes: bytes
    artifact_sha256: str
    limitations: str


def build_synthetic_training_vectors(
    *, seed: int = 42, count: int = 120
) -> list[list[float]]:
    """Generate deterministic synthetic normal Indian retail feature vectors for baseline training."""
    if count < MIN_TRAINING_SAMPLES:
        raise ValueError(f"Training sample count must be at least {MIN_TRAINING_SAMPLES}.")
    rng = random.Random(seed)
    vectors: list[list[float]] = []
    for _ in range(count):
        amount_minor = rng.randrange(10_000, 350_000, 100)  # ₹100 to ₹3,500 typical retail
        vectors.append(
            [
                math.log1p(amount_minor),
                float(rng.choice([1, 1, 1, 2])),  # tx_count_15m
                float(rng.choice([1, 1, 2, 3])),  # tx_count_1h
                float(rng.randint(1, 6)),  # tx_count_24h
                round(rng.uniform(0.4, 1.8), 4),  # amount_to_median_ratio
                1.0 if rng.random() < 0.15 else 0.0,  # new_counterparty_flag
                round(rng.uniform(0.1, 0.45), 4),  # top_counterparty_share_7d
                round(rng.uniform(0.0, 1.2), 4),  # inflow_to_outflow_ratio_24h
                0.0,  # rapid_pass_through_flag
                1.0 if rng.random() < 0.05 else 0.0,  # unusual_hour_flag
            ]
        )
    return vectors


def train_baseline_isolation_forest(
    training_vectors: list[list[float]],
    *,
    model_version: str = DEFAULT_MODEL_VERSION,
    training_source: str = "synthetic_indian_retail_baseline_v1",
    random_seed: int = 42,
    contamination: float = 0.05,
) -> TrainedModelArtifact:
    """Train and serialize a deterministic Isolation Forest baseline model."""
    if len(training_vectors) < MIN_TRAINING_SAMPLES:
        raise ValueError(
            f"Insufficient training data: {len(training_vectors)} samples "
            f"(minimum {MIN_TRAINING_SAMPLES} required)."
        )
    expected_dim = len(
        FeatureVector(
            feature_version=FEATURE_SCHEMA_VERSION,
            target_transaction_id=None,  # type: ignore[arg-type]
            target_amount_minor=0,
            target_direction="debit",
            tx_count_15m=1,
            tx_count_1h=1,
            tx_count_24h=1,
            tx_count_7d=1,
            total_inflow_24h_minor=0,
            total_outflow_24h_minor=0,
            avg_amount_minor=0,
            median_amount_minor=0,
            mad_amount_minor=0,
            amount_to_median_ratio=Decimal(1),
            distinct_counterparties_7d=0,
            new_counterparty_flag=False,
            new_counterparty_24h_count=0,
            new_counterparty_ratio_7d=Decimal(0),
            top_counterparty_share_7d=Decimal(0),
            inflow_to_outflow_ratio_24h=Decimal(0),
            rapid_pass_through_flag=False,
            hour_of_day_ist=12,
            unusual_hour_flag=False,
            has_sufficient_history=False,
            history_sample_count=0,
            data_quality_notes=[],
            peer_ids_15m=(),
            peer_ids_1h=(),
            pass_through_inflow_ids=(),
            same_counterparty_24h_ids=(),
        ).to_model_array()
    )
    arr = np.asarray(training_vectors, dtype=np.float64)
    if arr.ndim != 2 or arr.shape[1] != expected_dim or not np.isfinite(arr).all():
        raise ValueError(
            f"Expected finite feature matrix of shape (N, {expected_dim}), got {arr.shape}."
        )

    scaler = StandardScaler()
    scaled = scaler.fit_transform(arr)

    model = IsolationForest(
        n_estimators=100,
        contamination=contamination,
        random_state=random_seed,
    )
    model.fit(scaled)

    payload = {
        "model_name": MODEL_NAME,
        "model_version": model_version,
        "feature_schema_version": FEATURE_SCHEMA_VERSION,
        "scaler": scaler,
        "model": model,
    }
    artifact_bytes = pickle.dumps(payload, protocol=pickle.HIGHEST_PROTOCOL)
    artifact_sha256 = hashlib.sha256(artifact_bytes).hexdigest()

    return TrainedModelArtifact(
        model_name=MODEL_NAME,
        model_version=model_version,
        feature_schema_version=FEATURE_SCHEMA_VERSION,
        algorithm="IsolationForest",
        training_source=training_source,
        training_sample_count=len(training_vectors),
        random_seed=random_seed,
        artifact_bytes=artifact_bytes,
        artifact_sha256=artifact_sha256,
        limitations=(
            "Trained on synthetic baseline data only; produces an uncalibrated heuristic "
            "anomaly index (0-100), not a fraud probability."
        ),
    )


def score_with_isolation_forest(
    artifact_bytes: bytes,
    expected_sha256: str,
    features: FeatureVector,
) -> tuple[Decimal, str]:
    """Verify artifact integrity and compute bounded [0, 100] heuristic anomaly index."""
    actual_sha = hashlib.sha256(artifact_bytes).hexdigest()
    if actual_sha != expected_sha256:
        raise ValueError("ML model artifact SHA-256 integrity check failed.")

    payload = pickle.loads(artifact_bytes)
    if payload.get("feature_schema_version") != features.feature_version:
        raise ValueError("Feature schema version mismatch between model and feature vector.")

    scaler: StandardScaler = payload["scaler"]
    model: IsolationForest = payload["model"]

    vec = np.asarray([features.to_model_array()], dtype=np.float64)
    if not np.isfinite(vec).all():
        raise ValueError("Feature vector contains non-finite values.")
    scaled = scaler.transform(vec)
    # decision_function > 0 for inliers, < 0 for outliers (typically around [-0.5, 0.5]).
    raw_decision = float(model.decision_function(scaled)[0])
    # Map smoothly to [0, 100] where more negative decision => higher anomaly index.
    sigmoid_anomaly = 1.0 / (1.0 + math.exp(6.0 * raw_decision))
    bounded = max(0.0, min(100.0, sigmoid_anomaly * 100.0))
    score_dec = Decimal(str(bounded)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return score_dec, str(payload["model_version"])
