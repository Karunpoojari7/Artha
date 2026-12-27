"""Reproducible synthetic transaction dataset generator for Model 2 benchmarking.

Generates >= 10,000 labelled transactions across isolated synthetic users split
strictly by `user_id` into `train`, `validation`, and `test` sets.
All data is purely synthetic and must not be treated as real fraud ground truth.
"""

from __future__ import annotations

import csv
import json
import random
import uuid
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path

DEFAULT_SEED = 42
DEFAULT_OUT_DIR = Path(__file__).resolve().parents[1] / "datasets" / "anomaly_detection"
_IST_OFFSET = timedelta(hours=5, minutes=30)

_SPLIT_USER_COUNTS = {
    "train": 90,
    "validation": 30,
    "test": 30,
}

_NORMAL_MERCHANTS = [
    "grocery@okaxis",
    "metro_rail@okicici",
    "power_utility@sbi",
    "broadband_bill@hdfc",
    "pharmacy@okaxis",
    "cafe_coffee@ybl",
    "fuel_station@icici",
    "milk_daily@okaxis",
]


def _ist_to_utc(day_base_utc: datetime, ist_hour: int, ist_minute: int) -> datetime:
    ist_dt = day_base_utc + _IST_OFFSET
    target_ist = ist_dt.replace(hour=ist_hour, minute=ist_minute, second=0, microsecond=0)
    return target_ist - _IST_OFFSET


def _det_uuid(rng: random.Random) -> str:
    return str(uuid.UUID(int=rng.getrandbits(128), version=4))


def generate_dataset(
    *,
    seed: int = DEFAULT_SEED,
    out_dir: Path = DEFAULT_OUT_DIR,
) -> dict[str, object]:
    rng = random.Random(seed)
    out_dir.mkdir(parents=True, exist_ok=True)

    rows: list[dict[str, object]] = []
    start_date = datetime(2026, 9, 25, 0, 0, tzinfo=UTC)

    split_counter: Counter[str] = Counter()
    label_counter: Counter[int] = Counter()
    scenario_counter: Counter[str] = Counter()

    user_idx = 0
    for split_name, n_users in _SPLIT_USER_COUNTS.items():
        for local_i in range(n_users):
            user_idx += 1
            user_id = f"syn_user_{user_idx:04d}"
            account_id = f"syn_acc_{user_idx:04d}"

            # 10% of users are sparse-history new users (<5 txns)
            is_sparse_user = local_i % 10 == 0
            typical_median = rng.choice([50_000, 100_000, 180_000, 250_000])
            user_cps = rng.sample(_NORMAL_MERCHANTS, k=5)
            primary_channel = rng.choice(["UPI", "UPI", "IMPS"])

            if is_sparse_user:
                n_normal = rng.randint(2, 4)
                for j in range(n_normal):
                    ts = _ist_to_utc(
                        start_date + timedelta(days=80 + j * 2),
                        rng.randint(9, 20),
                        rng.randint(0, 59),
                    )
                    rows.append(
                        {
                            "transaction_id": _det_uuid(rng),
                            "user_id": user_id,
                            "account_id": account_id,
                            "split": split_name,
                            "occurred_at": ts.isoformat(),
                            "amount_minor": int(typical_median * rng.uniform(0.7, 1.3)),
                            "direction": "debit",
                            "transaction_type": primary_channel,
                            "counterparty": rng.choice(user_cps),
                            "ground_truth_label": 0,
                            "scenario_tag": "edge_sparse_history",
                            "expected_category": "none",
                        }
                    )
                continue

            # Regular 80-day history (~75 normal txns per user)
            for day_offset in range(82):
                day_dt = start_date + timedelta(days=day_offset)

                # Monthly salary credit on day 1, 31, 61
                if day_offset in (1, 31, 61):
                    ts = _ist_to_utc(day_dt, 10, rng.randint(0, 30))
                    rows.append(
                        {
                            "transaction_id": _det_uuid(rng),
                            "user_id": user_id,
                            "account_id": account_id,
                            "split": split_name,
                            "occurred_at": ts.isoformat(),
                            "amount_minor": typical_median * 12,
                            "direction": "credit",
                            "transaction_type": "NEFT",
                            "counterparty": f"employer_{user_idx:04d}@corp",
                            "ground_truth_label": 0,
                            "scenario_tag": "normal_salary",
                            "expected_category": "none",
                        }
                    )

                # Recurring utility/subscription on day 5, 35, 65
                if day_offset in (5, 35, 65):
                    ts = _ist_to_utc(day_dt, rng.randint(11, 16), rng.randint(0, 59))
                    rows.append(
                        {
                            "transaction_id": _det_uuid(rng),
                            "user_id": user_id,
                            "account_id": account_id,
                            "split": split_name,
                            "occurred_at": ts.isoformat(),
                            "amount_minor": int(typical_median * 1.1),
                            "direction": "debit",
                            "transaction_type": primary_channel,
                            "counterparty": user_cps[0],
                            "ground_truth_label": 0,
                            "scenario_tag": "normal_utility_subscription",
                            "expected_category": "none",
                        }
                    )

                # Daily/regular UPI spend (approx 85% of days)
                if rng.random() < 0.85:
                    ts = _ist_to_utc(day_dt, rng.randint(9, 21), rng.randint(0, 59))
                    rows.append(
                        {
                            "transaction_id": _det_uuid(rng),
                            "user_id": user_id,
                            "account_id": account_id,
                            "split": split_name,
                            "occurred_at": ts.isoformat(),
                            "amount_minor": max(
                                10_000, int(typical_median * rng.uniform(0.6, 1.45))
                            ),
                            "direction": "debit",
                            "transaction_type": primary_channel,
                            "counterparty": rng.choice(user_cps),
                            "ground_truth_label": 0,
                            "scenario_tag": "normal_regular_upi",
                            "expected_category": "none",
                        }
                    )

            # Edge cases (normal, label=0) on days 83-85
            # 1. Travel / seasonal moderate spend (1.8x median, familiar/normal hours)
            ts_travel = _ist_to_utc(start_date + timedelta(days=83), 15, 20)
            rows.append(
                {
                    "transaction_id": _det_uuid(rng),
                    "user_id": user_id,
                    "account_id": account_id,
                    "split": split_name,
                    "occurred_at": ts_travel.isoformat(),
                    "amount_minor": int(typical_median * 1.8),
                    "direction": "debit",
                    "transaction_type": primary_channel,
                    "counterparty": rng.choice(user_cps),
                    "ground_truth_label": 0,
                    "scenario_tag": "normal_travel_seasonal",
                    "expected_category": "none",
                }
            )
            # 2. Legitimate small new beneficiary
            ts_new_cp = _ist_to_utc(start_date + timedelta(days=84), 14, 10)
            rows.append(
                {
                    "transaction_id": _det_uuid(rng),
                    "user_id": user_id,
                    "account_id": account_id,
                    "split": split_name,
                    "occurred_at": ts_new_cp.isoformat(),
                    "amount_minor": min(250_000, int(typical_median * 0.9)),
                    "direction": "debit",
                    "transaction_type": primary_channel,
                    "counterparty": f"bookshop_{user_idx}@okaxis",
                    "ground_truth_label": 0,
                    "scenario_tag": "edge_legitimate_new_beneficiary",
                    "expected_category": "none",
                }
            )
            # 3. Equal-timestamp normal pair
            ts_eq = _ist_to_utc(start_date + timedelta(days=85), 17, 0)
            for _ in range(2):
                rows.append(
                    {
                        "transaction_id": _det_uuid(rng),
                        "user_id": user_id,
                        "account_id": account_id,
                        "split": split_name,
                        "occurred_at": ts_eq.isoformat(),
                        "amount_minor": int(typical_median * 0.8),
                        "direction": "debit",
                        "transaction_type": primary_channel,
                        "counterparty": user_cps[1],
                        "ground_truth_label": 0,
                        "scenario_tag": "edge_equal_timestamp",
                        "expected_category": "none",
                    }
                )

            # Anomalous scenarios (label=1) spaced cleanly across days 86-93
            # 1. Amount spike
            rows.append(
                {
                    "transaction_id": _det_uuid(rng),
                    "user_id": user_id,
                    "account_id": account_id,
                    "split": split_name,
                    "occurred_at": _ist_to_utc(start_date + timedelta(days=86), 13, 15).isoformat(),
                    "amount_minor": typical_median * rng.randint(6, 12),
                    "direction": "debit",
                    "transaction_type": primary_channel,
                    "counterparty": user_cps[0],
                    "ground_truth_label": 1,
                    "scenario_tag": "anom_amount_spike",
                    "expected_category": "amount",
                }
            )

            # 2. Burst velocity (3 rapid debits within 10 mins)
            burst_day = start_date + timedelta(days=87)
            for b_i in range(3):
                rows.append(
                    {
                        "transaction_id": _det_uuid(rng),
                        "user_id": user_id,
                        "account_id": account_id,
                        "split": split_name,
                        "occurred_at": _ist_to_utc(burst_day, 16, 10 + b_i * 3).isoformat(),
                        "amount_minor": int(typical_median * 1.2),
                        "direction": "debit",
                        "transaction_type": primary_channel,
                        "counterparty": user_cps[b_i % len(user_cps)],
                        "ground_truth_label": b_i == 2 and 1 or 0,
                        "scenario_tag": "anom_burst_velocity" if b_i == 2 else "normal_regular_upi",
                        "expected_category": "frequency" if b_i == 2 else "none",
                    }
                )

            # 3. Repeated transfers to new beneficiary (2 within 24h)
            ben_day = start_date + timedelta(days=89)
            new_ben = f"unknown_ben_{user_idx}@upi"
            for r_i in range(2):
                rows.append(
                    {
                        "transaction_id": _det_uuid(rng),
                        "user_id": user_id,
                        "account_id": account_id,
                        "split": split_name,
                        "occurred_at": _ist_to_utc(ben_day, 12 + r_i * 2, 0).isoformat(),
                        "amount_minor": max(600_000, typical_median * 2),
                        "direction": "debit",
                        "transaction_type": primary_channel,
                        "counterparty": new_ben,
                        "ground_truth_label": 1,
                        "scenario_tag": "anom_new_beneficiary_high",
                        "expected_category": "beneficiary",
                    }
                )

            # 4. Unusual late-night IST timing + elevated amount
            rows.append(
                {
                    "transaction_id": _det_uuid(rng),
                    "user_id": user_id,
                    "account_id": account_id,
                    "split": split_name,
                    "occurred_at": _ist_to_utc(start_date + timedelta(days=90), 2, 30).isoformat(),
                    "amount_minor": max(600_000, typical_median * 3),
                    "direction": "debit",
                    "transaction_type": primary_channel,
                    "counterparty": user_cps[2],
                    "ground_truth_label": 1,
                    "scenario_tag": "anom_unusual_timing",
                    "expected_category": "timing",
                }
            )

            # 5. Behavioral unseen channel + high amount
            unseen_ch = "RTGS" if primary_channel != "RTGS" else "CARD"
            rows.append(
                {
                    "transaction_id": _det_uuid(rng),
                    "user_id": user_id,
                    "account_id": account_id,
                    "split": split_name,
                    "occurred_at": _ist_to_utc(start_date + timedelta(days=91), 14, 45).isoformat(),
                    "amount_minor": typical_median * 4,
                    "direction": "debit",
                    "transaction_type": unseen_ch,
                    "counterparty": user_cps[0],
                    "ground_truth_label": 1,
                    "scenario_tag": "anom_behavioral_channel_shift",
                    "expected_category": "behavioral",
                }
            )

            # 6. Rapid pass-through relationship (inflow followed 10m later by >= 85% debit)
            pt_day = start_date + timedelta(days=92)
            inflow_amt = max(1_000_000, typical_median * 6)
            rows.append(
                {
                    "transaction_id": _det_uuid(rng),
                    "user_id": user_id,
                    "account_id": account_id,
                    "split": split_name,
                    "occurred_at": _ist_to_utc(pt_day, 15, 0).isoformat(),
                    "amount_minor": inflow_amt,
                    "direction": "credit",
                    "transaction_type": "IMPS",
                    "counterparty": f"inflow_src_{user_idx}@upi",
                    "ground_truth_label": 0,
                    "scenario_tag": "edge_irregular_income_bonus",
                    "expected_category": "none",
                }
            )
            rows.append(
                {
                    "transaction_id": _det_uuid(rng),
                    "user_id": user_id,
                    "account_id": account_id,
                    "split": split_name,
                    "occurred_at": _ist_to_utc(pt_day, 15, 10).isoformat(),
                    "amount_minor": int(inflow_amt * 0.90),
                    "direction": "debit",
                    "transaction_type": primary_channel,
                    "counterparty": f"mule_out_{user_idx}@upi",
                    "ground_truth_label": 1,
                    "scenario_tag": "anom_relationship_passthrough",
                    "expected_category": "relationship",
                }
            )

            # 7. Combined multi-category anomaly
            rows.append(
                {
                    "transaction_id": _det_uuid(rng),
                    "user_id": user_id,
                    "account_id": account_id,
                    "split": split_name,
                    "occurred_at": _ist_to_utc(start_date + timedelta(days=93), 3, 15).isoformat(),
                    "amount_minor": typical_median * 8,
                    "direction": "debit",
                    "transaction_type": unseen_ch,
                    "counterparty": f"combined_target_{user_idx}@upi",
                    "ground_truth_label": 1,
                    "scenario_tag": "anom_combined_multi",
                    "expected_category": "amount",
                }
            )

    # Sort deterministically by user_id, occurred_at, transaction_id
    rows.sort(key=lambda r: (str(r["user_id"]), str(r["occurred_at"]), str(r["transaction_id"])))

    for r in rows:
        split_counter[str(r["split"])] += 1
        label_counter[int(r["ground_truth_label"])] += 1
        scenario_counter[str(r["scenario_tag"])] += 1

    csv_path = out_dir / "model2_synthetic_transactions.csv"
    fieldnames = [
        "transaction_id",
        "user_id",
        "account_id",
        "split",
        "occurred_at",
        "amount_minor",
        "direction",
        "transaction_type",
        "counterparty",
        "ground_truth_label",
        "scenario_tag",
        "expected_category",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    manifest = {
        "dataset_name": "artha_model2_synthetic_benchmark_v1",
        "seed": seed,
        "disclaimer": (
            "Purely synthetic benchmark dataset for Model 2 evaluation. "
            "Does not represent real customer transactions or confirmed fraud ground truth."
        ),
        "total_transactions": len(rows),
        "user_splits": _SPLIT_USER_COUNTS,
        "split_transaction_counts": dict(split_counter),
        "label_distribution": {
            "normal_or_edge_0": label_counter[0],
            "anomalous_1": label_counter[1],
            "anomalous_prevalence": round(label_counter[1] / len(rows), 4),
        },
        "scenario_counts": dict(sorted(scenario_counter.items())),
        "csv_file": str(csv_path.name),
    }
    manifest_path = out_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


if __name__ == "__main__":
    summary = generate_dataset()
    print(json.dumps(summary, indent=2))
