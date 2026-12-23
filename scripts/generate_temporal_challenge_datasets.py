"""Generate independent synthetic temporal challenge datasets for ARTHA Milestone 13.2.

Completely independent from datasets/pilot_expanded/ (different account IDs, counterparties,
timestamps, and transaction templates). Ground-truth labels are stored separately from
transaction payloads so they cannot leak into SENTINEL inputs.
"""

from __future__ import annotations

import csv
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

OUT_DIR = Path(__file__).resolve().parents[1] / "datasets" / "temporal_challenge"


def _iso(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def generate_all() -> dict[str, object]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    base = datetime(2026, 5, 10, 6, 0, 0, tzinfo=UTC)  # 11:30 IST

    records: list[dict[str, object]] = []
    labels: dict[str, dict[str, object]] = {}
    seq = 1

    def add_tx(
        account_key: str,
        dt: datetime,
        amount_minor: int,
        direction: str,
        tx_type: str,
        counterparty: str,
        description: str,
        is_suspicious: bool,
        pattern: str,
        *,
        is_burst_onset: bool = False,
    ) -> str:
        nonlocal seq
        tx_ref = f"TC-TX-{seq:05d}"
        seq += 1
        records.append(
            {
                "tx_ref": tx_ref,
                "account_key": account_key,
                "occurred_at": _iso(dt),
                "amount_minor": amount_minor,
                "direction": direction,
                "transaction_type": tx_type,
                "counterparty": counterparty,
                "description": description,
            }
        )
        labels[tx_ref] = {
            "account_key": account_key,
            "is_suspicious": is_suspicious,
            "pattern": pattern,
            "is_burst_onset": is_burst_onset,
        }
        return tx_ref

    # Helper to seed clean baseline history (10 prior benign transactions over 10 days)
    def seed_baseline(account_key: str, start_offset_days: int, known_cps: list[str], base_amt: int) -> None:
        t0 = base - timedelta(days=start_offset_days)
        for i in range(10):
            add_tx(
                account_key,
                t0 + timedelta(days=i, hours=(i % 4)),
                base_amt + (i * 5_000),
                "debit" if i % 3 != 0 else "credit",
                "UPI",
                known_cps[i % len(known_cps)],
                f"Baseline synthetic tx {i+1}",
                False,
                "baseline_history",
            )

    # 1. Account TC-ACC-01: Burst-onset suspicious activity mixed with normal transactions
    # Baseline median ~450,000 paise (Rs 4,500); burst onset Rs 12,000 (2.67x < 3.0x)
    # so immediate score = 15.00 (< 35), while retrospective catches burst onset via VEL-001 + CP-002.
    seed_baseline("TC-ACC-01", 15, ["TC-GROCER-01", "TC-UTILITY-01", "TC-EMPLOYER-01"], 430_000)
    # Normal morning coffee & transit
    add_tx("TC-ACC-01", base + timedelta(hours=1), 45_000, "debit", "UPI", "TC-GROCER-01", "Morning groceries", False, "mixed_benign")
    # Burst onset at t0: Rs 12,000 debit to new counterparty
    t_burst = base + timedelta(hours=3)
    add_tx("TC-ACC-01", t_burst, 1_200_000, "debit", "IMPS", "TC-NEW-MULE-A1", "Urgent transfer 1", True, "burst_onset", is_burst_onset=True)
    # Follow-on burst within 4m, 8m, 12m, 25m (also triggers VEL-002 5+ tx in 1h)
    add_tx("TC-ACC-01", t_burst + timedelta(minutes=4), 1_250_000, "debit", "IMPS", "TC-NEW-MULE-A1", "Urgent transfer 2", True, "burst_followup")
    add_tx("TC-ACC-01", t_burst + timedelta(minutes=8), 1_300_000, "debit", "IMPS", "TC-NEW-MULE-A1", "Urgent transfer 3", True, "burst_followup")
    add_tx("TC-ACC-01", t_burst + timedelta(minutes=12), 1_350_000, "debit", "IMPS", "TC-NEW-MULE-A1", "Urgent transfer 4", True, "burst_followup")
    add_tx("TC-ACC-01", t_burst + timedelta(minutes=25), 1_400_000, "debit", "IMPS", "TC-NEW-MULE-A1", "Urgent transfer 5", True, "burst_followup")

    # 2. Account TC-ACC-02: Rapid pass-through & delayed pass-through
    seed_baseline("TC-ACC-02", 16, ["TC-RENT-02", "TC-CAFE-02", "TC-SALARY-02"], 200_000)
    t_in = base + timedelta(days=1, hours=2)
    add_tx("TC-ACC-02", t_in, 4_500_000, "credit", "NEFT", "TC-EXT-SENDER-02", "Incoming funds", False, "inflow_context")
    # Rapid pass-through within 18m (80% of inflow)
    add_tx("TC-ACC-02", t_in + timedelta(minutes=18), 3_600_000, "debit", "IMPS", "TC-OFFSHORE-CP-02", "Rapid pass-through", True, "rapid_pass_through")
    # Delayed pass-through 3 hours later (still high value to new counterparty)
    add_tx("TC-ACC-02", t_in + timedelta(hours=3), 5_500_000, "debit", "RTGS", "TC-DELAYED-CP-02", "Delayed high-value drain", True, "delayed_pass_through")

    # 3. Account TC-ACC-03: Legitimate high-frequency retail & shared beneficiary (must NOT trigger FPs)
    seed_baseline("TC-ACC-03", 18, ["TC-FAMILY-03", "TC-METRO-03", "TC-PHARM-03"], 120_000)
    t_legit = base + timedelta(days=2, hours=4)
    # 2 legitimate small payments to known merchants 20m apart, plus recurring known family transfer
    add_tx("TC-ACC-03", t_legit, 35_000, "debit", "UPI", "TC-METRO-03", "Metro card recharge", False, "legit_frequent")
    add_tx("TC-ACC-03", t_legit + timedelta(minutes=22), 65_000, "debit", "UPI", "TC-PHARM-03", "Pharmacy bill", False, "legit_frequent")
    add_tx("TC-ACC-03", t_legit + timedelta(hours=2), 180_000, "debit", "UPI", "TC-FAMILY-03", "Monthly family support", False, "legit_shared_beneficiary")
    add_tx("TC-ACC-03", t_legit + timedelta(days=1), 190_000, "debit", "UPI", "TC-FAMILY-03", "Additional family expense", False, "legit_shared_beneficiary")

    # 4. Account TC-ACC-04: Distributed window suspicious + late-night ATO burst
    seed_baseline("TC-ACC-04", 20, ["TC-KIRANA-04", "TC-FUEL-04", "TC-CORP-04"], 480_000)
    # Late night IST (20:00 UTC = 01:30 IST) burst; onset Rs 11,000 (2.2x < 3.0x)
    t_night = datetime(2026, 5, 13, 20, 0, 0, tzinfo=UTC)
    add_tx("TC-ACC-04", t_night, 1_100_000, "debit", "UPI", "TC-ATO-BENEF-04", "Late night transfer 1", True, "ato_burst_onset", is_burst_onset=True)
    add_tx("TC-ACC-04", t_night + timedelta(minutes=4), 1_600_000, "debit", "UPI", "TC-ATO-BENEF-04", "Late night transfer 2", True, "ato_burst_followup")
    add_tx("TC-ACC-04", t_night + timedelta(minutes=9), 1_700_000, "debit", "UPI", "TC-ATO-BENEF-04", "Late night transfer 3", True, "ato_burst_followup")
    # Normal daytime tx next day
    add_tx("TC-ACC-04", t_night + timedelta(hours=14), 85_000, "debit", "UPI", "TC-KIRANA-04", "Daytime groceries", False, "mixed_benign")

    # 5. Account TC-ACC-05: Distributed multi-hour structuring across 6 hours (new counterparty)
    seed_baseline("TC-ACC-05", 14, ["TC-BILL-05", "TC-BOOK-05", "TC-DINING-05"], 460_000)
    t_dist = base + timedelta(days=4, hours=1)
    add_tx("TC-ACC-05", t_dist, 1_200_000, "debit", "NEFT", "TC-STRUCT-CP-05", "Tranche 1", True, "distributed_burst_onset", is_burst_onset=True)
    add_tx("TC-ACC-05", t_dist + timedelta(hours=2), 1_500_000, "debit", "NEFT", "TC-STRUCT-CP-05", "Tranche 2", True, "distributed_structuring")
    add_tx("TC-ACC-05", t_dist + timedelta(hours=4), 1_600_000, "debit", "NEFT", "TC-STRUCT-CP-05", "Tranche 3", True, "distributed_structuring")

    tx_path = OUT_DIR / "transactions.csv"
    with tx_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(
            fh,
            fieldnames=[
                "tx_ref",
                "account_key",
                "occurred_at",
                "amount_minor",
                "direction",
                "transaction_type",
                "counterparty",
                "description",
            ],
        )
        writer.writeheader()
        writer.writerows(records)

    labels_path = OUT_DIR / "ground_truth_labels.json"
    labels_path.write_text(json.dumps(labels, indent=2), encoding="utf-8")

    summary = {
        "total_transactions": len(records),
        "suspicious_transactions": sum(1 for v in labels.values() if v["is_suspicious"]),
        "benign_transactions": sum(1 for v in labels.values() if not v["is_suspicious"]),
        "burst_onset_transactions": sum(1 for v in labels.values() if v["is_burst_onset"]),
        "accounts": sorted({str(r["account_key"]) for r in records}),
    }
    (OUT_DIR / "dataset_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    print(json.dumps(generate_all(), indent=2))
