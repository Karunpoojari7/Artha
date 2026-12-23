"""Deterministic, Decimal-safe feature engineering with strict future-data leakage prevention."""

import math
import uuid
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

FEATURE_SCHEMA_VERSION = "feat-0.1.0"
MIN_HISTORY_SAMPLES = 5
_IST_OFFSET = timedelta(hours=5, minutes=30)


def _as_utc(dt: datetime) -> datetime:
    return dt.astimezone(UTC) if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def _quantize_4(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def _quantize_2(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class TxnRecord:
    """Canonical immutable transaction snapshot used by ARTHA SENTINEL."""

    id: uuid.UUID
    amount_minor: int
    direction: str
    transaction_type: str | None
    counterparty: str | None
    occurred_at: datetime


@dataclass(frozen=True)
class FeatureVector:
    """Reproducible feature vector for a target transaction and its strict prior history."""

    feature_version: str
    target_transaction_id: uuid.UUID
    target_amount_minor: int
    target_direction: str
    tx_count_15m: int
    tx_count_1h: int
    tx_count_24h: int
    tx_count_7d: int
    total_inflow_24h_minor: int
    total_outflow_24h_minor: int
    avg_amount_minor: int
    median_amount_minor: int
    mad_amount_minor: int
    amount_to_median_ratio: Decimal
    distinct_counterparties_7d: int
    new_counterparty_flag: bool
    new_counterparty_24h_count: int
    new_counterparty_ratio_7d: Decimal
    top_counterparty_share_7d: Decimal
    inflow_to_outflow_ratio_24h: Decimal
    rapid_pass_through_flag: bool
    hour_of_day_ist: int
    unusual_hour_flag: bool
    has_sufficient_history: bool
    history_sample_count: int
    data_quality_notes: list[str]
    # Evidence peer IDs for traceability
    peer_ids_15m: tuple[uuid.UUID, ...]
    peer_ids_1h: tuple[uuid.UUID, ...]
    pass_through_inflow_ids: tuple[uuid.UUID, ...]
    same_counterparty_24h_ids: tuple[uuid.UUID, ...]

    def to_model_array(self) -> list[float]:
        """Convert to fixed-order numeric feature list matching FEATURE_SCHEMA_VERSION."""
        return [
            math.log1p(self.target_amount_minor),
            float(self.tx_count_15m),
            float(self.tx_count_1h),
            float(self.tx_count_24h),
            float(self.amount_to_median_ratio),
            1.0 if self.new_counterparty_flag else 0.0,
            float(self.top_counterparty_share_7d),
            float(self.inflow_to_outflow_ratio_24h),
            1.0 if self.rapid_pass_through_flag else 0.0,
            1.0 if self.unusual_hour_flag else 0.0,
        ]

    def to_dict(self) -> dict[str, object]:
        return {
            "feature_version": self.feature_version,
            "target_amount_minor": self.target_amount_minor,
            "target_direction": self.target_direction,
            "tx_count_15m": self.tx_count_15m,
            "tx_count_1h": self.tx_count_1h,
            "tx_count_24h": self.tx_count_24h,
            "tx_count_7d": self.tx_count_7d,
            "total_inflow_24h_minor": self.total_inflow_24h_minor,
            "total_outflow_24h_minor": self.total_outflow_24h_minor,
            "avg_amount_minor": self.avg_amount_minor,
            "median_amount_minor": self.median_amount_minor,
            "mad_amount_minor": self.mad_amount_minor,
            "amount_to_median_ratio": str(self.amount_to_median_ratio),
            "distinct_counterparties_7d": self.distinct_counterparties_7d,
            "new_counterparty_flag": self.new_counterparty_flag,
            "new_counterparty_24h_count": self.new_counterparty_24h_count,
            "new_counterparty_ratio_7d": str(self.new_counterparty_ratio_7d),
            "top_counterparty_share_7d": str(self.top_counterparty_share_7d),
            "inflow_to_outflow_ratio_24h": str(self.inflow_to_outflow_ratio_24h),
            "rapid_pass_through_flag": self.rapid_pass_through_flag,
            "hour_of_day_ist": self.hour_of_day_ist,
            "unusual_hour_flag": self.unusual_hour_flag,
            "has_sufficient_history": self.has_sufficient_history,
            "history_sample_count": self.history_sample_count,
            "data_quality_notes": list(self.data_quality_notes),
        }


def _integer_median(sorted_vals: list[int]) -> int:
    n = len(sorted_vals)
    if n == 0:
        return 0
    mid = n // 2
    if n % 2 == 1:
        return sorted_vals[mid]
    return (sorted_vals[mid - 1] + sorted_vals[mid]) // 2


def compute_transaction_features(
    target: TxnRecord,
    account_history: list[TxnRecord],
) -> FeatureVector:
    """Compute reproducible features using ONLY transactions at or before target.occurred_at."""
    target_ts = _as_utc(target.occurred_at)

    # Strict temporal guard: exclude target itself and any future transactions to prevent leakage.
    prior = [
        h for h in account_history if h.id != target.id and _as_utc(h.occurred_at) <= target_ts
    ]
    prior.sort(key=lambda h: (_as_utc(h.occurred_at), str(h.id)))

    notes: list[str] = []
    history_count = len(prior)
    has_sufficient_history = history_count >= MIN_HISTORY_SAMPLES
    if not has_sufficient_history:
        notes.append(
            f"Limited account history ({history_count} prior transactions; "
            f"minimum {MIN_HISTORY_SAMPLES} recommended for personal baseline)."
        )
    if not target.counterparty:
        notes.append("Target transaction is missing counterparty metadata.")

    w_15m = target_ts - timedelta(minutes=15)
    w_1h = target_ts - timedelta(hours=1)
    w_24h = target_ts - timedelta(hours=24)
    w_7d = target_ts - timedelta(days=7)
    w_30m = target_ts - timedelta(minutes=30)

    peers_15m = [h for h in prior if _as_utc(h.occurred_at) >= w_15m]
    peers_1h = [h for h in prior if _as_utc(h.occurred_at) >= w_1h]
    peers_24h = [h for h in prior if _as_utc(h.occurred_at) >= w_24h]
    peers_7d = [h for h in prior if _as_utc(h.occurred_at) >= w_7d]

    # Include target in window counts for velocity
    tx_count_15m = len(peers_15m) + 1
    tx_count_1h = len(peers_1h) + 1
    tx_count_24h = len(peers_24h) + 1
    tx_count_7d = len(peers_7d) + 1

    total_inflow_24h = sum(h.amount_minor for h in peers_24h if h.direction == "credit") + (
        target.amount_minor if target.direction == "credit" else 0
    )
    total_outflow_24h = sum(h.amount_minor for h in peers_24h if h.direction == "debit") + (
        target.amount_minor if target.direction == "debit" else 0
    )

    prior_amounts = sorted(h.amount_minor for h in prior)
    if prior_amounts:
        avg_amount = int(
            (Decimal(sum(prior_amounts)) / Decimal(len(prior_amounts))).quantize(
                Decimal(1), rounding=ROUND_HALF_UP
            )
        )
        median_amount = _integer_median(prior_amounts)
        abs_devs = sorted(abs(a - median_amount) for a in prior_amounts)
        mad_amount = _integer_median(abs_devs)
    else:
        avg_amount = target.amount_minor
        median_amount = target.amount_minor
        mad_amount = 0

    if median_amount > 0:
        amount_ratio = _quantize_4(Decimal(target.amount_minor) / Decimal(median_amount))
    else:
        amount_ratio = Decimal("1.0000")

    prior_counterparties = {h.counterparty for h in prior if h.counterparty}
    new_cp_flag = bool(target.counterparty and target.counterparty not in prior_counterparties)

    same_cp_24h = [
        h for h in peers_24h if target.counterparty and h.counterparty == target.counterparty
    ]
    # Check if counterparty was newly introduced within the last 24h
    older_than_24h_cps = {
        h.counterparty for h in prior if _as_utc(h.occurred_at) < w_24h and h.counterparty
    }
    if target.counterparty and target.counterparty not in older_than_24h_cps:
        new_cp_24h_count = len(same_cp_24h) + 1
    else:
        new_cp_24h_count = 0

    cp_7d_list = [h.counterparty for h in peers_7d if h.counterparty]
    if target.counterparty:
        cp_7d_list.append(target.counterparty)
    cp_counts_7d = Counter(cp_7d_list)
    distinct_cp_7d = len(cp_counts_7d)
    if cp_7d_list:
        top_share = _quantize_4(
            Decimal(max(cp_counts_7d.values())) / Decimal(len(cp_7d_list))
        )
        new_cp_7d_hits = sum(1 for cp in cp_7d_list if cp not in older_than_24h_cps)
        new_cp_ratio_7d = _quantize_4(Decimal(new_cp_7d_hits) / Decimal(len(cp_7d_list)))
    else:
        top_share = Decimal("0.0000")
        new_cp_ratio_7d = Decimal("0.0000")

    if total_outflow_24h > 0:
        inflow_outflow_ratio = _quantize_4(Decimal(total_inflow_24h) / Decimal(total_outflow_24h))
    else:
        inflow_outflow_ratio = _quantize_4(Decimal(0))

    # Pass-through check: recent credit within 30m followed by debit >= 70% of that credit
    recent_inflows = [
        h for h in prior if h.direction == "credit" and _as_utc(h.occurred_at) >= w_30m
    ]
    recent_inflow_sum = sum(h.amount_minor for h in recent_inflows)
    rapid_pass_through = (
        target.direction == "debit"
        and recent_inflow_sum > 0
        and Decimal(target.amount_minor) >= Decimal(recent_inflow_sum) * Decimal("0.70")
    )

    ist_dt = target_ts + _IST_OFFSET
    hour_ist = ist_dt.hour
    unusual_hour = 0 <= hour_ist < 5

    return FeatureVector(
        feature_version=FEATURE_SCHEMA_VERSION,
        target_transaction_id=target.id,
        target_amount_minor=target.amount_minor,
        target_direction=target.direction,
        tx_count_15m=tx_count_15m,
        tx_count_1h=tx_count_1h,
        tx_count_24h=tx_count_24h,
        tx_count_7d=tx_count_7d,
        total_inflow_24h_minor=total_inflow_24h,
        total_outflow_24h_minor=total_outflow_24h,
        avg_amount_minor=avg_amount,
        median_amount_minor=median_amount,
        mad_amount_minor=mad_amount,
        amount_to_median_ratio=amount_ratio,
        distinct_counterparties_7d=distinct_cp_7d,
        new_counterparty_flag=new_cp_flag,
        new_counterparty_24h_count=new_cp_24h_count,
        new_counterparty_ratio_7d=new_cp_ratio_7d,
        top_counterparty_share_7d=top_share,
        inflow_to_outflow_ratio_24h=inflow_outflow_ratio,
        rapid_pass_through_flag=rapid_pass_through,
        hour_of_day_ist=hour_ist,
        unusual_hour_flag=unusual_hour,
        has_sufficient_history=has_sufficient_history,
        history_sample_count=history_count,
        data_quality_notes=notes,
        peer_ids_15m=tuple(h.id for h in peers_15m),
        peer_ids_1h=tuple(h.id for h in peers_1h),
        pass_through_inflow_ids=tuple(h.id for h in recent_inflows),
        same_counterparty_24h_ids=tuple(h.id for h in same_cp_24h),
    )


def compute_temporal_stage_features(
    target: TxnRecord,
    account_history: list[TxnRecord],
    *,
    stage: str = "immediate",
    evaluation_as_of: datetime | None = None,
) -> FeatureVector:
    """Compute stage-aware features: causal for immediate, forward-windowed for evolving/retrospective."""
    if stage == "immediate":
        return compute_transaction_features(target, account_history)

    base = compute_transaction_features(target, account_history)
    target_ts = _as_utc(target.occurred_at)
    if evaluation_as_of is not None:
        eval_ts = _as_utc(evaluation_as_of)
    else:
        all_ts = [_as_utc(h.occurred_at) for h in account_history]
        eval_ts = max([target_ts, *all_ts])

    if eval_ts <= target_ts:
        return base

    follow_on = [
        h
        for h in account_history
        if h.id != target.id and target_ts < _as_utc(h.occurred_at) <= eval_ts
    ]
    follow_on.sort(key=lambda h: (_as_utc(h.occurred_at), str(h.id)))

    fwd_15m = [h for h in follow_on if _as_utc(h.occurred_at) <= target_ts + timedelta(minutes=15)]
    fwd_1h = [h for h in follow_on if _as_utc(h.occurred_at) <= target_ts + timedelta(hours=1)]
    fwd_24h = [h for h in follow_on if _as_utc(h.occurred_at) <= target_ts + timedelta(hours=24)]

    peer_ids_15m = tuple(dict.fromkeys([*base.peer_ids_15m, *(h.id for h in fwd_15m)]))
    peer_ids_1h = tuple(dict.fromkeys([*base.peer_ids_1h, *(h.id for h in fwd_1h)]))

    fwd_same_cp_24h = [
        h for h in fwd_24h if target.counterparty and h.counterparty == target.counterparty
    ]
    same_cp_24h_ids = tuple(
        dict.fromkeys([*base.same_counterparty_24h_ids, *(h.id for h in fwd_same_cp_24h)])
    )
    new_cp_24h_count = base.new_counterparty_24h_count
    if new_cp_24h_count > 0:
        new_cp_24h_count += len(fwd_same_cp_24h)
    elif target.counterparty and base.new_counterparty_flag and fwd_same_cp_24h:
        new_cp_24h_count = 1 + len(fwd_same_cp_24h)

    total_inflow_24h = base.total_inflow_24h_minor + sum(
        h.amount_minor for h in fwd_24h if h.direction == "credit"
    )
    total_outflow_24h = base.total_outflow_24h_minor + sum(
        h.amount_minor for h in fwd_24h if h.direction == "debit"
    )
    if total_outflow_24h > 0:
        inflow_outflow_ratio = _quantize_4(Decimal(total_inflow_24h) / Decimal(total_outflow_24h))
    else:
        inflow_outflow_ratio = _quantize_4(Decimal(0))

    notes = list(base.data_quality_notes)
    notes.append(
        f"Temporal stage '{stage}' observed {len(follow_on)} subsequent transaction(s) up to "
        f"{eval_ts.isoformat()} while preserving the causal baseline at {target_ts.isoformat()}."
    )

    return FeatureVector(
        feature_version=base.feature_version,
        target_transaction_id=base.target_transaction_id,
        target_amount_minor=base.target_amount_minor,
        target_direction=base.target_direction,
        tx_count_15m=base.tx_count_15m + len(fwd_15m),
        tx_count_1h=base.tx_count_1h + len(fwd_1h),
        tx_count_24h=base.tx_count_24h + len(fwd_24h),
        tx_count_7d=base.tx_count_7d + len(follow_on),
        total_inflow_24h_minor=total_inflow_24h,
        total_outflow_24h_minor=total_outflow_24h,
        avg_amount_minor=base.avg_amount_minor,
        median_amount_minor=base.median_amount_minor,
        mad_amount_minor=base.mad_amount_minor,
        amount_to_median_ratio=base.amount_to_median_ratio,
        distinct_counterparties_7d=base.distinct_counterparties_7d,
        new_counterparty_flag=base.new_counterparty_flag,
        new_counterparty_24h_count=new_cp_24h_count,
        new_counterparty_ratio_7d=base.new_counterparty_ratio_7d,
        top_counterparty_share_7d=base.top_counterparty_share_7d,
        inflow_to_outflow_ratio_24h=inflow_outflow_ratio,
        rapid_pass_through_flag=base.rapid_pass_through_flag,
        hour_of_day_ist=base.hour_of_day_ist,
        unusual_hour_flag=base.unusual_hour_flag,
        has_sufficient_history=base.has_sufficient_history,
        history_sample_count=base.history_sample_count,
        data_quality_notes=notes,
        peer_ids_15m=peer_ids_15m,
        peer_ids_1h=peer_ids_1h,
        pass_through_inflow_ids=base.pass_through_inflow_ids,
        same_counterparty_24h_ids=same_cp_24h_ids,
    )
