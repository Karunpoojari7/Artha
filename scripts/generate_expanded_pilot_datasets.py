"""Deterministic generator for Milestone 13.1 expanded synthetic pilot datasets (seed=20261223)."""

from __future__ import annotations

import csv
import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

IST = timezone(timedelta(hours=5, minutes=30))
ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "datasets" / "pilot_expanded"
SEED = 20261223

FIELDNAMES = [
    "date",
    "amount",
    "direction",
    "channel",
    "counterparty",
    "upi_ref",
    "merchant",
    "transaction_id",
    "description",
]


def _write_scenario(
    split: str,
    name: str,
    rows: list[dict[str, str]],
    labels: dict[str, str],
    extra_meta: dict[str, object] | None = None,
) -> None:
    target = OUT_DIR / split / name
    target.mkdir(parents=True, exist_ok=True)
    with (target / "transactions.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(rows)

    gt: dict[str, object] = {
        "split": split,
        "scenario": name,
        "seed": SEED,
        "total_transactions": len(rows),
        "benign_count": sum(1 for v in labels.values() if v == "benign"),
        "suspicious_count": sum(1 for v in labels.values() if v == "suspicious"),
        "labels": labels,
    }
    if extra_meta:
        gt.update(extra_meta)
    (target / "ground_truth.json").write_text(json.dumps(gt, indent=2), encoding="utf-8")


def _build_split(split: str, rng: random.Random, scale: int) -> dict[str, int]:
    base_dt = datetime(2026, 11, 1, 9, 0, tzinfo=IST)
    counts: dict[str, int] = {}

    def _row(
        dt: datetime,
        amt: float,
        direction: str,
        channel: str,
        cp: str,
        merchant: str,
        tx_id: str,
        desc: str,
    ) -> dict[str, str]:
        return {
            "date": dt.isoformat(),
            "amount": f"{amt:.2f}",
            "direction": direction,
            "channel": channel,
            "counterparty": cp,
            "upi_ref": f"UPI{tx_id}" if channel == "UPI" else "",
            "merchant": merchant,
            "transaction_id": tx_id,
            "description": desc,
        }

    # Scenario A: Mule Account Activity (benign baseline + rapid & delayed pass-through + mule sweeps)
    rows_a, labels_a = [], {}
    for i in range(25 * scale):
        tx_id = f"{split[:1].upper()}A_B_{i:03d}"
        rows_a.append(
            _row(
                base_dt + timedelta(hours=i * 6),
                round(rng.uniform(250, 2200), 2),
                "debit",
                "UPI",
                f"retail_shop_{i % 5}@okaxis",
                f"Retail Shop {i % 5}",
                tx_id,
                "Normal retail purchase",
            )
        )
        labels_a[tx_id] = "benign"
    burst_t = base_dt + timedelta(days=10, hours=-8)  # 01:00 IST
    for j in range(30 * scale):
        tx_id = f"{split[:1].upper()}A_S_{j:03d}"
        is_in = j % 2 == 0
        rows_a.append(
            _row(
                burst_t + timedelta(minutes=j * 3),
                round(rng.uniform(35000, 68000), 2),
                "credit" if is_in else "debit",
                "UPI" if not is_in else "IMPS",
                f"mule_src_{j}@okicici" if is_in else "mule_collector_88@okhdfcbank",
                "",
                tx_id,
                "Rapid mule pass-through leg" if not is_in else "Unrelated inbound credit",
            )
        )
        labels_a[tx_id] = "suspicious"
    _write_scenario(split, "scenario_a_mule_activity", rows_a, labels_a)
    counts["scenario_a_mule_activity"] = len(rows_a)

    # Scenario B: Layered Money Trail (baseline + multi-hop + circular + shared beneficiaries)
    rows_b, labels_b = [], {}
    for i in range(20 * scale):
        tx_id = f"{split[:1].upper()}B_B_{i:03d}"
        rows_b.append(
            _row(
                base_dt + timedelta(hours=i * 8),
                round(rng.uniform(400, 3500), 2),
                "debit",
                "POS",
                f"metro_store_{i % 4}@ybl",
                f"Metro Store {i % 4}",
                tx_id,
                "Regular POS spend",
            )
        )
        labels_b[tx_id] = "benign"
    layer_t = base_dt + timedelta(days=12, hours=-7)  # 02:00 IST
    for j in range(35 * scale):
        tx_id = f"{split[:1].upper()}B_S_{j:03d}"
        rows_b.append(
            _row(
                layer_t + timedelta(minutes=j * 4),
                round(rng.uniform(42000, 95000), 2),
                "credit" if j % 5 == 0 else "debit",
                "UPI",
                f"layer_hop_{j % 3}@okaxis" if j % 5 != 0 else "layer_hop_0@okaxis",
                "",
                tx_id,
                "Layered multi-hop transfer",
            )
        )
        labels_b[tx_id] = "suspicious"
    _write_scenario(split, "scenario_b_layered_money_trail", rows_b, labels_b)
    counts["scenario_b_layered_money_trail"] = len(rows_b)

    # Scenario C: Account Takeover (baseline + synthetic auth anomalies + late-night drains)
    rows_c, labels_c = [], {}
    for i in range(25 * scale):
        tx_id = f"{split[:1].upper()}C_B_{i:03d}"
        rows_c.append(
            _row(
                base_dt + timedelta(hours=i * 7),
                round(rng.uniform(300, 1800), 2),
                "debit",
                "UPI",
                f"daily_vendor_{i % 6}@okaxis",
                f"Daily Vendor {i % 6}",
                tx_id,
                "Daytime vendor payment",
            )
        )
        labels_c[tx_id] = "benign"
    ato_t = base_dt + timedelta(days=14, hours=-6)  # 03:00 IST
    auth_events = [
        {"event": "FAILED_LOGIN_BURST", "count": 5, "ip": "198.51.100.77", "at": (ato_t - timedelta(minutes=4)).isoformat()},
        {"event": "LOGIN_NEW_DEVICE", "device_id": "synth-dev-99", "ip": "198.51.100.77", "at": (ato_t - timedelta(minutes=1)).isoformat()},
    ]
    for j in range(25 * scale):
        tx_id = f"{split[:1].upper()}C_S_{j:03d}"
        rows_c.append(
            _row(
                ato_t + timedelta(minutes=j * 2),
                round(rng.uniform(22000, 48000), 2),
                "debit",
                "UPI",
                "ato_drain_target@okhdfcbank",
                "",
                tx_id,
                "Post-ATO rapid drain",
            )
        )
        labels_c[tx_id] = "suspicious"
    _write_scenario(
        split,
        "scenario_c_account_takeover",
        rows_c,
        labels_c,
        extra_meta={"synthetic_auth_events": auth_events},
    )
    counts["scenario_c_account_takeover"] = len(rows_c)

    # Scenario D: Merchant & Payment Anomalies (baseline + near-threshold structuring + high-freq)
    rows_d, labels_d = [], {}
    for i in range(20 * scale):
        tx_id = f"{split[:1].upper()}D_B_{i:03d}"
        rows_d.append(
            _row(
                base_dt + timedelta(hours=i * 9),
                round(rng.uniform(500, 2900), 2),
                "debit",
                "POS",
                f"normal_merch_{i % 4}@okicici",
                f"Normal Merch {i % 4}",
                tx_id,
                "Standard merchant purchase",
            )
        )
        labels_d[tx_id] = "benign"
    merch_t = base_dt + timedelta(days=15, hours=-7)  # 02:00 IST
    for j in range(30 * scale):
        tx_id = f"{split[:1].upper()}D_S_{j:03d}"
        rows_d.append(
            _row(
                merch_t + timedelta(minutes=j * 3),
                round(rng.uniform(47500, 49900), 2),
                "debit",
                "UPI",
                "shell_merchant_77@okaxis",
                "Shell Electronics 77",
                tx_id,
                "Near-threshold merchant split",
            )
        )
        labels_d[tx_id] = "suspicious"
    _write_scenario(split, "scenario_d_merchant_anomalies", rows_d, labels_d)
    counts["scenario_d_merchant_anomalies"] = len(rows_d)

    # Scenario E: Benign Activity (salary NEFT, rent, utilities, legitimate high-value, business transfers)
    rows_e, labels_e = [], {}
    for i in range(65 * scale):
        tx_id = f"{split[:1].upper()}E_B_{i:03d}"
        dt = base_dt + timedelta(hours=i * 5)
        if i % 15 == 0:
            r = _row(dt, 75000.00, "credit", "NEFT", "employer_payroll_corp", "", tx_id, "Salary credit")
        elif i % 15 == 1:
            r = _row(dt, 24000.00, "debit", "NEFT", "landlord_housing_01", "", tx_id, "Monthly rent")
        elif i % 15 == 2:
            r = _row(dt, 15000.00, "debit", "NEFT", "mutual_fund_sip", "", tx_id, "SIP investment")
        else:
            r = _row(
                dt,
                round(rng.uniform(180, 3200), 2),
                "debit",
                "UPI",
                f"trusted_payee_{i % 8}@okaxis",
                f"Trusted Payee {i % 8}",
                tx_id,
                "Regular household spend",
            )
        rows_e.append(r)
        labels_e[tx_id] = "benign"
    _write_scenario(split, "scenario_e_benign_activity", rows_e, labels_e)
    counts["scenario_e_benign_activity"] = len(rows_e)

    return counts


def main() -> None:
    rng = random.Random(SEED)
    tuning = _build_split("tuning", rng, scale=1)   # 275 txs
    holdout = _build_split("holdout", rng, scale=1) # 275 txs (total = 550 txs)
    print("Tuning:", tuning, "Total:", sum(tuning.values()))
    print("Holdout:", holdout, "Total:", sum(holdout.values()))


if __name__ == "__main__":
    main()
