"""Explainable statistical and deterministic behavioral anomaly detector (Model 2)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from app.modules.artha_anomaly_detection.feature_extractor import AnomalyFeatureContext
from intelligence.features import TxnRecord

MODEL_VERSION = "m2-1.0.0"
MODEL_VERSION_DIRECTION_CALIBRATED = "m2-1.1.0"
BASELINE_VERSION_DIRECTION_CALIBRATED = "m2-base-1.1"
DIRECTION_MIN_SAMPLES = 2
DETECTION_METHOD = "statistical_behavioral_v1"

# Category caps prevent double-counting correlated indicators within the same dimension.
_CATEGORY_CAP: dict[str, int] = {
    "amount": 35,
    "frequency": 30,
    "beneficiary": 30,
    "timing": 20,
    "behavioral": 20,
    "relationship": 30,
}


@dataclass(frozen=True)
class DetectedIndicator:
    indicator_code: str
    category: str
    severity: str
    title: str
    explanation: str
    evidence_json: dict[str, object]
    weight: int


@dataclass(frozen=True)
class AnomalyDetectionResult:
    status: str
    anomaly_score: Decimal | None
    confidence_level: str
    baseline_quality: str
    detection_method: str
    model_version: str
    indicators: list[DetectedIndicator]
    limitations: list[str]


def _resolve_direction_amount_metrics(
    target: TxnRecord,
    ctx: AnomalyFeatureContext,
) -> tuple[str, int, int, int, int, Decimal, Decimal, Decimal]:
    """Select direction-specific baseline when >= DIRECTION_MIN_SAMPLES, else combined."""
    baseline = ctx.baseline
    direction = (target.direction or "").strip().lower()
    if direction == "debit":
        dir_count = baseline.debit_sample_count
        dir_med = baseline.debit_median_minor
        dir_mad = baseline.debit_mad_minor
        dir_p90 = baseline.debit_p90_minor
    elif direction == "credit":
        dir_count = baseline.credit_sample_count
        dir_med = baseline.credit_median_minor
        dir_mad = baseline.credit_mad_minor
        dir_p90 = baseline.credit_p90_minor
    else:
        dir_count = 0
        dir_med = 0
        dir_mad = 0
        dir_p90 = 0

    if dir_count >= DIRECTION_MIN_SAMPLES and dir_med > 0:
        scope = direction
        med, mad, p90 = dir_med, dir_mad, dir_p90
    else:
        scope = "combined_fallback"
        med = baseline.median_amount_minor
        mad = baseline.mad_amount_minor
        p90 = baseline.p90_amount_minor

    if med > 0:
        ratio = (Decimal(target.amount_minor) / Decimal(med)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        scale = Decimal(max(mad, med // 10, 1))
        mad_z = (Decimal(abs(target.amount_minor - med)) / scale).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
    else:
        ratio = Decimal("0.00")
        mad_z = Decimal("0.00")

    p90_ratio = (
        (Decimal(target.amount_minor) / Decimal(p90)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        if p90 > 0
        else Decimal("0.00")
    )
    return scope, dir_count, med, mad, p90, ratio, mad_z, p90_ratio


def detect_transaction_anomalies(
    target: TxnRecord,
    ctx: AnomalyFeatureContext,
) -> AnomalyDetectionResult:
    """Evaluate all 6 behavioral anomaly categories against personal baseline (m2-1.0.0)."""
    return _run_detection(target, ctx, direction_aware=False)


def detect_transaction_anomalies_v1_1(
    target: TxnRecord,
    ctx: AnomalyFeatureContext,
) -> AnomalyDetectionResult:
    """Evaluate all 6 behavioral categories with direction-aware amount calibration (m2-1.1.0)."""
    return _run_detection(target, ctx, direction_aware=True)


def _run_detection(
    target: TxnRecord,
    ctx: AnomalyFeatureContext,
    *,
    direction_aware: bool,
) -> AnomalyDetectionResult:
    """Shared deterministic evaluation across m2-1.0.0 and direction-calibrated m2-1.1.0."""
    base = ctx.base_features
    baseline = ctx.baseline
    model_version = MODEL_VERSION_DIRECTION_CALIBRATED if direction_aware else MODEL_VERSION
    limitations: list[str] = list(base.data_quality_notes)
    limitations.append(
        "Behavioral anomaly detection measures deviation from personal historical activity "
        "and does not confirm fraud."
    )

    if baseline.baseline_status == "INSUFFICIENT_DATA":
        limitations.append(
            f"Personal baseline has {baseline.sample_count} prior transaction(s); "
            "minimum 5 required before assigning a behavioral anomaly score."
        )
        return AnomalyDetectionResult(
            status="INSUFFICIENT_DATA",
            anomaly_score=None,
            confidence_level="low",
            baseline_quality=baseline.baseline_status,
            detection_method=DETECTION_METHOD,
            model_version=model_version,
            indicators=[],
            limitations=limitations,
        )

    if baseline.baseline_status == "STALE":
        limitations.append(
            "Personal baseline is stale (>30 days since last recorded transaction); "
            "interpret deviations with reduced confidence."
        )
    elif baseline.baseline_status == "BUILDING":
        limitations.append(
            f"Personal baseline is still building ({baseline.sample_count} transactions; "
            "15+ recommended for high confidence)."
        )

    indicators: list[DetectedIndicator] = []

    # 1. Unusual transaction amount
    if direction_aware:
        (
            scope,
            dir_count,
            amt_med,
            amt_mad,
            amt_p90,
            amt_ratio,
            mad_z,
            p90_ratio,
        ) = _resolve_direction_amount_metrics(target, ctx)
        if scope == "combined_fallback":
            limitations.append(
                f"Direction-specific history for '{target.direction}' has {dir_count} sample(s) "
                f"(minimum {DIRECTION_MIN_SAMPLES}); fell back to combined baseline."
            )
    else:
        scope = "combined"
        dir_count = baseline.sample_count
        amt_med = baseline.median_amount_minor
        amt_mad = baseline.mad_amount_minor
        amt_p90 = baseline.p90_amount_minor
        amt_ratio = base.amount_to_median_ratio
        mad_z = ctx.robust_mad_zscore
        p90_ratio = ctx.amount_to_p90_ratio

    if amt_med > 0 and (
        amt_ratio >= Decimal("5.0")
        or (amt_ratio >= Decimal("3.0") and mad_z >= Decimal("4.0"))
    ):
        ev: dict[str, object] = {
            "target_amount_minor": target.amount_minor,
            "baseline_median_minor": amt_med,
            "baseline_mad_minor": amt_mad,
            "amount_to_median_ratio": str(amt_ratio),
            "robust_mad_zscore": str(mad_z),
        }
        if direction_aware:
            ev["baseline_scope"] = scope
            ev["direction_sample_count"] = dir_count
            ev["baseline_version"] = BASELINE_VERSION_DIRECTION_CALIBRATED
        indicators.append(
            DetectedIndicator(
                indicator_code="ANOM-AMT-001",
                category="amount",
                severity="high",
                title="Sharp deviation from personal median amount",
                explanation=(
                    f"Transaction amount is {amt_ratio}x the personal "
                    f"baseline median (MAD z-score {mad_z})."
                ),
                evidence_json=ev,
                weight=30,
            )
        )
    elif amt_p90 > 0 and p90_ratio >= Decimal("2.0"):
        ev2: dict[str, object] = {
            "target_amount_minor": target.amount_minor,
            "baseline_p90_minor": amt_p90,
            "amount_to_p90_ratio": str(p90_ratio),
        }
        if direction_aware:
            ev2["baseline_scope"] = scope
            ev2["direction_sample_count"] = dir_count
            ev2["baseline_version"] = BASELINE_VERSION_DIRECTION_CALIBRATED
        indicators.append(
            DetectedIndicator(
                indicator_code="ANOM-AMT-002",
                category="amount",
                severity="medium",
                title="Amount exceeds personal 90th-percentile baseline",
                explanation=(
                    f"Transaction amount is {p90_ratio}x the personal "
                    "90th-percentile transaction value."
                ),
                evidence_json=ev2,
                weight=18,
            )
        )

    # 2. Transaction frequency and burst anomalies
    if base.tx_count_15m >= 3 or base.tx_count_1h >= 5:
        indicators.append(
            DetectedIndicator(
                indicator_code="ANOM-FREQ-001",
                category="frequency",
                severity="high",
                title="Short-window transaction frequency burst",
                explanation=(
                    f"Detected {base.tx_count_15m} transaction(s) in 15m and "
                    f"{base.tx_count_1h} in 1h, above normal personal cadence."
                ),
                evidence_json={
                    "tx_count_15m": base.tx_count_15m,
                    "tx_count_1h": base.tx_count_1h,
                    "peer_ids_15m": [str(pid) for pid in base.peer_ids_15m],
                },
                weight=26,
            )
        )
    elif base.tx_count_24h >= 4 and ctx.daily_velocity_ratio >= Decimal("3.0"):
        indicators.append(
            DetectedIndicator(
                indicator_code="ANOM-FREQ-002",
                category="frequency",
                severity="medium",
                title="Elevated 24-hour transaction velocity",
                explanation=(
                    f"24-hour count ({base.tx_count_24h}) is {ctx.daily_velocity_ratio}x "
                    "the personal daily average."
                ),
                evidence_json={
                    "tx_count_24h": base.tx_count_24h,
                    "avg_daily_tx_count": str(baseline.avg_daily_tx_count),
                    "daily_velocity_ratio": str(ctx.daily_velocity_ratio),
                },
                weight=18,
            )
        )

    # 3. New or unusual beneficiary activity
    if base.new_counterparty_flag and target.direction == "debit":
        threshold_minor = max(baseline.median_amount_minor, 500_000)
        if target.amount_minor >= threshold_minor:
            indicators.append(
                DetectedIndicator(
                    indicator_code="ANOM-BEN-001",
                    category="beneficiary",
                    severity="medium",
                    title="First-seen beneficiary for notable debit",
                    explanation=(
                        "Debit was sent to a beneficiary not present in prior recorded history "
                        "above typical personal value."
                    ),
                    evidence_json={
                        "new_counterparty": True,
                        "target_amount_minor": target.amount_minor,
                        "threshold_minor": threshold_minor,
                    },
                    weight=18,
                )
            )
    if base.new_counterparty_24h_count >= 2:
        indicators.append(
            DetectedIndicator(
                indicator_code="ANOM-BEN-002",
                category="beneficiary",
                severity="high",
                title="Repeated transfers to newly introduced beneficiary",
                explanation=(
                    f"{base.new_counterparty_24h_count} transaction(s) within 24 hours "
                    "to a beneficiary not seen prior to 24 hours ago."
                ),
                evidence_json={
                    "new_counterparty_24h_count": base.new_counterparty_24h_count,
                    "same_counterparty_24h_ids": [
                        str(cid) for cid in base.same_counterparty_24h_ids
                    ],
                },
                weight=24,
            )
        )

    # 4. Unusual transaction timing
    if ctx.is_unusual_personal_hour:
        is_high_val = (
            baseline.median_amount_minor > 0
            and target.amount_minor >= max(baseline.median_amount_minor * 2, 500_000)
        )
        indicators.append(
            DetectedIndicator(
                indicator_code="ANOM-TIME-001",
                category="timing",
                severity="medium" if is_high_val else "low",
                title="Unusual transaction hour relative to personal pattern",
                explanation=(
                    f"Transaction occurred at {base.hour_of_day_ist:02d}:xx IST, "
                    "which is atypical compared to established personal activity hours."
                ),
                evidence_json={
                    "hour_of_day_ist": base.hour_of_day_ist,
                    "late_night_ist_flag": base.unusual_hour_flag,
                    "personal_hour_share": str(ctx.hour_share),
                },
                weight=18 if is_high_val else 12,
            )
        )

    # 5. Behavioural deviation (channel / transaction type shift)
    if ctx.channel_is_unseen:
        indicators.append(
            DetectedIndicator(
                indicator_code="ANOM-BEH-001",
                category="behavioral",
                severity="medium",
                title="Unfamiliar payment channel compared to baseline",
                explanation=(
                    f"Channel '{ctx.target_channel}' has not been observed in the user's "
                    f"prior {baseline.sample_count}-transaction baseline."
                ),
                evidence_json={
                    "target_channel": ctx.target_channel,
                    "channel_share": str(ctx.channel_share),
                    "known_channels": list(baseline.channel_distribution.keys()),
                },
                weight=16,
            )
        )

    # 6. Unusual transaction relationship signals
    if base.rapid_pass_through_flag:
        indicators.append(
            DetectedIndicator(
                indicator_code="ANOM-REL-001",
                category="relationship",
                severity="high",
                title="Rapid pass-through fund movement pattern",
                explanation=(
                    "Outgoing debit accounts for at least 70% of funds received within "
                    "the preceding 30 minutes."
                ),
                evidence_json={
                    "pass_through_inflow_ids": [
                        str(pid) for pid in base.pass_through_inflow_ids
                    ],
                    "target_amount_minor": target.amount_minor,
                },
                weight=26,
            )
        )
    elif ctx.distinct_new_counterparties_24h >= 3 or (
        base.top_counterparty_share_7d >= Decimal("0.70") and base.distinct_counterparties_7d >= 2
    ):
        indicators.append(
            DetectedIndicator(
                indicator_code="ANOM-REL-002",
                category="relationship",
                severity="medium",
                title="Unusual 24h/7d counterparty relationship pattern",
                explanation=(
                    f"Observed {ctx.distinct_new_counterparties_24h} new counterparties in 24h "
                    f"and {base.top_counterparty_share_7d} top-counterparty share over 7 days."
                ),
                evidence_json={
                    "distinct_new_counterparties_24h": ctx.distinct_new_counterparties_24h,
                    "distinct_counterparties_7d": base.distinct_counterparties_7d,
                    "top_counterparty_share_7d": str(base.top_counterparty_share_7d),
                },
                weight=18,
            )
        )

    # Aggregate with per-category caps
    cat_totals: dict[str, int] = {}
    for ind in indicators:
        cat_totals[ind.category] = min(
            _CATEGORY_CAP.get(ind.category, 30),
            cat_totals.get(ind.category, 0) + ind.weight,
        )

    raw_score = min(100, sum(cat_totals.values()))
    score = Decimal(raw_score).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    if score >= Decimal("60.00"):
        status = "HIGHLY_ANOMALOUS"
    elif score >= Decimal("25.00"):
        status = "ANOMALOUS"
    else:
        status = "NORMAL"

    if baseline.baseline_status == "READY":
        confidence = "high"
    elif baseline.baseline_status == "BUILDING":
        confidence = "medium"
    else:
        confidence = "low"

    return AnomalyDetectionResult(
        status=status,
        anomaly_score=score,
        confidence_level=confidence,
        baseline_quality=baseline.baseline_status,
        detection_method=DETECTION_METHOD,
        model_version=model_version,
        indicators=indicators,
        limitations=limitations,
    )
