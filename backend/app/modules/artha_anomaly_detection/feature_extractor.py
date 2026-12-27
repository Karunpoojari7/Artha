"""Model 2 behavioral feature extraction reusing SENTINEL/intelligence primitives."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from intelligence.features import (
    FeatureVector,
    TxnRecord,
    _as_utc,
    _quantize_4,
    compute_transaction_features,
)

from app.modules.artha_anomaly_detection.baseline_service import (
    BaselineSnapshot,
    is_causal_prior_transaction,
)

_MIN_MAD_FLOOR_MINOR = 10_000  # ₹100 floor to avoid divide-by-zero on constant amounts


@dataclass(frozen=True)
class AnomalyFeatureContext:
    """Combined SENTINEL feature primitives and Model 2 personal baseline deviations."""

    base_features: FeatureVector
    baseline: BaselineSnapshot
    robust_mad_zscore: Decimal
    amount_to_p90_ratio: Decimal
    daily_velocity_ratio: Decimal
    target_channel: str
    channel_share: Decimal
    channel_is_unseen: bool
    hour_share: Decimal
    is_unusual_personal_hour: bool
    distinct_new_counterparties_24h: int
    total_counterparties_24h: int

    def to_snapshot_dict(self) -> dict[str, object]:
        payload = self.base_features.to_dict()
        payload["model2_baseline"] = {
            "baseline_version": self.baseline.baseline_version,
            "baseline_status": self.baseline.baseline_status,
            "sample_count": self.baseline.sample_count,
            "median_amount_minor": self.baseline.median_amount_minor,
            "mad_amount_minor": self.baseline.mad_amount_minor,
            "p90_amount_minor": self.baseline.p90_amount_minor,
            "avg_daily_tx_count": str(self.baseline.avg_daily_tx_count),
            "robust_mad_zscore": str(self.robust_mad_zscore),
            "amount_to_p90_ratio": str(self.amount_to_p90_ratio),
            "daily_velocity_ratio": str(self.daily_velocity_ratio),
            "target_channel": self.target_channel,
            "channel_share": str(self.channel_share),
            "channel_is_unseen": self.channel_is_unseen,
            "hour_share": str(self.hour_share),
            "is_unusual_personal_hour": self.is_unusual_personal_hour,
            "distinct_new_counterparties_24h": self.distinct_new_counterparties_24h,
            "total_counterparties_24h": self.total_counterparties_24h,
        }
        return payload


def extract_anomaly_features(
    target: TxnRecord,
    prior_transactions: list[TxnRecord],
    baseline: BaselineSnapshot,
) -> AnomalyFeatureContext:
    """Extract behavioral deviation features with strict temporal cutoff at target.occurred_at."""
    target_ts = _as_utc(target.occurred_at)
    w_24h = target_ts - timedelta(hours=24)

    prior = [
        tx
        for tx in prior_transactions
        if is_causal_prior_transaction(
            tx, as_of_utc=target_ts, exclude_transaction_id=target.id
        )
    ]
    base = compute_transaction_features(target, prior)
    peers_24h = [tx for tx in prior if _as_utc(tx.occurred_at) >= w_24h]
    older_cps = {tx.counterparty for tx in prior if _as_utc(tx.occurred_at) < w_24h and tx.counterparty}

    cps_24h = {tx.counterparty for tx in peers_24h if tx.counterparty}
    if target.counterparty:
        cps_24h.add(target.counterparty)
    new_cps_24h = {cp for cp in cps_24h if cp not in older_cps}

    if baseline.sample_count > 0 and baseline.median_amount_minor > 0:
        mad_denom = max(baseline.mad_amount_minor, _MIN_MAD_FLOOR_MINOR)
        mad_z = _quantize_4(
            Decimal(abs(target.amount_minor - baseline.median_amount_minor)) / Decimal(mad_denom)
        )
    else:
        mad_z = Decimal("0.0000")

    if baseline.p90_amount_minor > 0:
        p90_ratio = _quantize_4(Decimal(target.amount_minor) / Decimal(baseline.p90_amount_minor))
    else:
        p90_ratio = Decimal("1.0000")

    avg_daily = baseline.avg_daily_tx_count
    if avg_daily > Decimal("0.00"):
        vel_ratio = (Decimal(base.tx_count_24h) / avg_daily).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
    else:
        vel_ratio = Decimal(base.tx_count_24h).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    target_channel = (target.transaction_type or "UNKNOWN").upper()
    total_ch = sum(baseline.channel_distribution.values())
    ch_count = baseline.channel_distribution.get(target_channel, 0)
    channel_share = (
        _quantize_4(Decimal(ch_count) / Decimal(total_ch)) if total_ch > 0 else Decimal("0.0000")
    )
    channel_is_unseen = (
        baseline.baseline_status in {"BUILDING", "READY"}
        and target.transaction_type is not None
        and ch_count == 0
    )

    hour_key = f"{base.hour_of_day_ist:02d}"
    total_hr = sum(baseline.active_hours_histogram.values())
    hr_count = baseline.active_hours_histogram.get(hour_key, 0)
    hour_share = (
        _quantize_4(Decimal(hr_count) / Decimal(total_hr)) if total_hr > 0 else Decimal("0.0000")
    )
    is_unusual_personal_hour = (
        baseline.baseline_status == "READY" and hr_count == 0
    ) or base.unusual_hour_flag

    return AnomalyFeatureContext(
        base_features=base,
        baseline=baseline,
        robust_mad_zscore=mad_z,
        amount_to_p90_ratio=p90_ratio,
        daily_velocity_ratio=vel_ratio,
        target_channel=target_channel,
        channel_share=channel_share,
        channel_is_unseen=channel_is_unseen,
        hour_share=hour_share,
        is_unusual_personal_hour=is_unusual_personal_hour,
        distinct_new_counterparties_24h=len(new_cps_24h),
        total_counterparties_24h=len(cps_24h),
    )
