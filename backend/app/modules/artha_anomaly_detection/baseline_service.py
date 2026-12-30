"""User-isolated, temporally strict behavioral baseline computation for Model 2."""

from __future__ import annotations

import uuid
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import UserTransactionBaseline
from intelligence.features import TxnRecord, _as_utc, _integer_median

BASELINE_VERSION = "m2-base-1.0"
BASELINE_VERSION_V1_1 = "m2-base-1.1"
MIN_BASELINE_SAMPLES = 5
READY_BASELINE_SAMPLES = 15
DEFAULT_WINDOW_DAYS = 90
STALE_AFTER_DAYS = 30
_IST_OFFSET = timedelta(hours=5, minutes=30)


@dataclass(frozen=True)
class BaselineSnapshot:
    """Point-in-time behavioral baseline derived strictly from prior transactions."""

    baseline_version: str
    window_days: int
    sample_count: int
    baseline_status: str
    median_amount_minor: int
    mad_amount_minor: int
    p90_amount_minor: int
    avg_daily_tx_count: Decimal
    active_hours_histogram: dict[str, int]
    channel_distribution: dict[str, int]
    known_counterparties_count: int
    known_counterparties: frozenset[str]
    last_transaction_at: datetime | None
    debit_sample_count: int = 0
    debit_median_minor: int = 0
    debit_mad_minor: int = 0
    debit_p90_minor: int = 0
    credit_sample_count: int = 0
    credit_median_minor: int = 0
    credit_mad_minor: int = 0
    credit_p90_minor: int = 0


def _direction_stats(txs: list[TxnRecord], direction: str) -> tuple[int, int, int, int]:
    """Compute (count, median, MAD, P90) for a single direction ('debit' or 'credit')."""
    amounts = sorted(
        tx.amount_minor for tx in txs if (tx.direction or "").strip().lower() == direction
    )
    if not amounts:
        return (0, 0, 0, 0)
    med = _integer_median(amounts)
    mad = _integer_median(sorted(abs(a - med) for a in amounts))
    p90 = _percentile_sorted(amounts, 0.90)
    return (len(amounts), med, mad, p90)


def _percentile_sorted(sorted_vals: list[int], pct: float) -> int:
    if not sorted_vals:
        return 0
    idx = round((len(sorted_vals) - 1) * pct)
    idx = max(0, min(len(sorted_vals) - 1, idx))
    return sorted_vals[idx]


def is_causal_prior_transaction(
    tx: TxnRecord,
    *,
    as_of_utc: datetime,
    exclude_transaction_id: uuid.UUID | None = None,
) -> bool:
    """Return True iff `tx` is strictly prior to `as_of_utc` (deterministic ID tie-breaker)."""
    tx_ts = _as_utc(tx.occurred_at)
    if exclude_transaction_id is None:
        return tx_ts <= as_of_utc
    if tx.id == exclude_transaction_id:
        return False
    if tx_ts < as_of_utc:
        return True
    if tx_ts == as_of_utc:
        return str(tx.id) < str(exclude_transaction_id)
    return False


def compute_baseline_snapshot(
    prior_transactions: list[TxnRecord],
    *,
    as_of: datetime,
    exclude_transaction_id: uuid.UUID | None = None,
    window_days: int = DEFAULT_WINDOW_DAYS,
) -> BaselineSnapshot:
    """Compute a strictly causal baseline using only transactions prior to `as_of`."""
    as_of_utc = _as_utc(as_of)
    window_start = as_of_utc - timedelta(days=window_days)

    causal_all = [
        tx
        for tx in prior_transactions
        if is_causal_prior_transaction(
            tx, as_of_utc=as_of_utc, exclude_transaction_id=exclude_transaction_id
        )
    ]
    causal_all.sort(key=lambda tx: (_as_utc(tx.occurred_at), str(tx.id)))

    windowed = [tx for tx in causal_all if _as_utc(tx.occurred_at) >= window_start]
    sample_count = len(windowed)

    known_cps = frozenset(tx.counterparty for tx in causal_all if tx.counterparty)
    last_tx_at = _as_utc(causal_all[-1].occurred_at) if causal_all else None

    if sample_count < MIN_BASELINE_SAMPLES:
        status = "INSUFFICIENT_DATA"
    elif last_tx_at is not None and (as_of_utc - last_tx_at) > timedelta(days=STALE_AFTER_DAYS):
        status = "STALE"
    elif sample_count < READY_BASELINE_SAMPLES:
        status = "BUILDING"
    else:
        status = "READY"

    if not windowed:
        return BaselineSnapshot(
            baseline_version=BASELINE_VERSION,
            window_days=window_days,
            sample_count=0,
            baseline_status=status,
            median_amount_minor=0,
            mad_amount_minor=0,
            p90_amount_minor=0,
            avg_daily_tx_count=Decimal("0.00"),
            active_hours_histogram={},
            channel_distribution={},
            known_counterparties_count=len(known_cps),
            known_counterparties=known_cps,
            last_transaction_at=last_tx_at,
        )

    amounts = sorted(tx.amount_minor for tx in windowed)
    median_amt = _integer_median(amounts)
    abs_devs = sorted(abs(a - median_amt) for a in amounts)
    mad_amt = _integer_median(abs_devs)
    p90_amt = _percentile_sorted(amounts, 0.90)

    first_in_window = _as_utc(windowed[0].occurred_at)
    span_days = max(1, (as_of_utc - first_in_window).days + 1)
    avg_daily = (Decimal(sample_count) / Decimal(span_days)).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )

    hour_counts: Counter[str] = Counter()
    channel_counts: Counter[str] = Counter()
    for tx in windowed:
        ist_hour = (_as_utc(tx.occurred_at) + _IST_OFFSET).hour
        hour_counts[f"{ist_hour:02d}"] += 1
        channel = (tx.transaction_type or "UNKNOWN").upper()
        channel_counts[channel] += 1

    debit_count, debit_med, debit_mad, debit_p90 = _direction_stats(windowed, "debit")
    credit_count, credit_med, credit_mad, credit_p90 = _direction_stats(windowed, "credit")

    return BaselineSnapshot(
        baseline_version=BASELINE_VERSION,
        window_days=window_days,
        sample_count=sample_count,
        baseline_status=status,
        median_amount_minor=median_amt,
        mad_amount_minor=mad_amt,
        p90_amount_minor=p90_amt,
        avg_daily_tx_count=avg_daily,
        active_hours_histogram=dict(sorted(hour_counts.items())),
        channel_distribution=dict(sorted(channel_counts.items())),
        known_counterparties_count=len(known_cps),
        known_counterparties=known_cps,
        last_transaction_at=last_tx_at,
        debit_sample_count=debit_count,
        debit_median_minor=debit_med,
        debit_mad_minor=debit_mad,
        debit_p90_minor=debit_p90,
        credit_sample_count=credit_count,
        credit_median_minor=credit_med,
        credit_mad_minor=credit_mad,
        credit_p90_minor=credit_p90,
    )


def get_user_baseline_record(
    db: Session,
    *,
    user_id: uuid.UUID,
    scope_account_id: uuid.UUID | None,
) -> UserTransactionBaseline | None:
    stmt = select(UserTransactionBaseline).where(UserTransactionBaseline.user_id == user_id)
    if scope_account_id is None:
        stmt = stmt.where(UserTransactionBaseline.scope_account_id.is_(None))
    else:
        stmt = stmt.where(UserTransactionBaseline.scope_account_id == scope_account_id)
    return db.scalar(stmt)


def upsert_user_baseline(
    db: Session,
    *,
    user_id: uuid.UUID,
    scope_account_id: uuid.UUID | None,
    snapshot: BaselineSnapshot,
    computed_at: datetime,
) -> UserTransactionBaseline:
    """Persist or update a user-isolated baseline snapshot."""
    existing = get_user_baseline_record(
        db, user_id=user_id, scope_account_id=scope_account_id
    )
    if existing is None:
        existing = UserTransactionBaseline(
            user_id=user_id,
            scope_account_id=scope_account_id,
        )
        db.add(existing)

    existing.baseline_version = snapshot.baseline_version
    existing.window_days = snapshot.window_days
    existing.sample_count = snapshot.sample_count
    existing.baseline_status = snapshot.baseline_status
    existing.median_amount_minor = snapshot.median_amount_minor
    existing.mad_amount_minor = snapshot.mad_amount_minor
    existing.p90_amount_minor = snapshot.p90_amount_minor
    existing.avg_daily_tx_count = snapshot.avg_daily_tx_count
    existing.active_hours_histogram = dict(snapshot.active_hours_histogram)
    existing.channel_distribution = dict(snapshot.channel_distribution)
    existing.known_counterparties_count = snapshot.known_counterparties_count
    existing.last_transaction_at = snapshot.last_transaction_at
    existing.computed_at = _as_utc(computed_at)
    db.flush()
    return existing
