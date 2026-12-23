"""Generate Milestone 19 10-scenario synthetic institutional pilot validation suite."""

from __future__ import annotations

import csv
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

OUT_DIR = Path(__file__).resolve().parents[1] / "datasets" / "pilot_m19"


def _iso(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def generate_all() -> dict[str, object]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    base = datetime(2026, 7, 1, 7, 0, 0, tzinfo=UTC)

    records: list[dict[str, object]] = []
    labels: dict[str, dict[str, object]] = {}
    scenarios_meta: list[dict[str, object]] = []
    seq = 1

    def add_tx(
        scenario_id: str,
        split: str,
        account_key: str,
        dt: datetime,
        amount_minor: int,
        direction: str,
        tx_type: str,
        counterparty: str,
        description: str,
        is_suspicious: bool,
    ) -> None:
        nonlocal seq
        tx_ref = f"M19-TX-{seq:05d}"
        seq += 1
        records.append(
            {
                "scenario_id": scenario_id,
                "split": split,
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
            "scenario_id": scenario_id,
            "split": split,
            "account_key": account_key,
            "is_suspicious": is_suspicious,
        }

    def seed_baseline(
        scenario_id: str,
        split: str,
        account_key: str,
        anchor: datetime,
        cps: list[str],
        base_amt: int,
        count: int = 8,
    ) -> None:
        t0 = anchor - timedelta(days=count + 2)
        for i in range(count):
            add_tx(
                scenario_id,
                split,
                account_key,
                t0 + timedelta(days=i, hours=(i % 3)),
                base_amt + (i * 10_000),
                "debit" if i % 4 != 0 else "credit",
                "UPI",
                cps[i % len(cps)],
                f"Baseline history {i + 1}",
                False,
            )

    # 1. M19-S01: Mule-account activity (multiple unrelated inflows -> rapid outward transfers)
    seed_baseline("M19-S01", "holdout", "M19-ACC-MULE", base, ["M19-GROC-1", "M19-UTIL-1"], 200_000)
    add_tx("M19-S01", "holdout", "M19-ACC-MULE", base, 2_500_000, "credit", "UPI", "M19-VICTIM-A", "Inflow 1", False)
    add_tx("M19-S01", "holdout", "M19-ACC-MULE", base + timedelta(minutes=5), 2_600_000, "credit", "UPI", "M19-VICTIM-B", "Inflow 2", False)
    add_tx("M19-S01", "holdout", "M19-ACC-MULE", base + timedelta(minutes=9), 4_600_000, "debit", "IMPS", "M19-MULE-HUB", "Rapid outward drain", True)
    scenarios_meta.append({"scenario_id": "M19-S01", "name": "Mule-account activity", "expected_outcome": "ALERT+CASE", "expected_rules": ["FM-001", "CP-001", "VAL-002"]})

    # 2. M19-S02: Layered financial transactions (multi-hop outflow)
    seed_baseline("M19-S02", "holdout", "M19-ACC-LAYER", base + timedelta(days=1), ["M19-CAFE-2", "M19-FUEL-2"], 180_000)
    t2 = base + timedelta(days=1, hours=1)
    add_tx("M19-S02", "holdout", "M19-ACC-LAYER", t2, 5_200_000, "debit", "RTGS", "M19-HOP-1", "Layer hop 1", True)
    add_tx("M19-S02", "holdout", "M19-ACC-LAYER", t2 + timedelta(minutes=6), 1_600_000, "debit", "IMPS", "M19-HOP-1", "Layer hop 2", True)
    scenarios_meta.append({"scenario_id": "M19-S02", "name": "Layered financial transactions", "expected_outcome": "TRACE+ALERT", "expected_rules": ["VAL-001", "VAL-002", "CP-001", "CP-002"]})

    # 3. M19-S03: Account takeover (late-night IST + burst)
    seed_baseline("M19-S03", "holdout", "M19-ACC-ATO", base + timedelta(days=2), ["M19-MART-3", "M19-PHARM-3"], 450_000)
    t3 = datetime(2026, 7, 3, 19, 50, 0, tzinfo=UTC)  # 01:20 IST
    add_tx("M19-S03", "holdout", "M19-ACC-ATO", t3, 1_150_000, "debit", "UPI", "M19-ATO-DEST", "ATO burst 1", True)
    add_tx("M19-S03", "holdout", "M19-ACC-ATO", t3 + timedelta(minutes=4), 1_550_000, "debit", "UPI", "M19-ATO-DEST", "ATO burst 2", True)
    add_tx("M19-S03", "holdout", "M19-ACC-ATO", t3 + timedelta(minutes=9), 1_650_000, "debit", "UPI", "M19-ATO-DEST", "ATO burst 3", True)
    scenarios_meta.append({"scenario_id": "M19-S03", "name": "Account takeover", "expected_outcome": "EVOLVING_DETECT+ESCALATE", "expected_rules": ["TIME-001", "VEL-001", "CP-002"]})

    # 4. M19-S04: Rapid pass-through transactions
    seed_baseline("M19-S04", "holdout", "M19-ACC-PASS", base + timedelta(days=3), ["M19-DINING-4"], 210_000)
    t4 = base + timedelta(days=3, hours=2)
    add_tx("M19-S04", "holdout", "M19-ACC-PASS", t4, 4_000_000, "credit", "NEFT", "M19-EXT-SRC", "Pass-through credit", False)
    add_tx("M19-S04", "holdout", "M19-ACC-PASS", t4 + timedelta(minutes=12), 3_500_000, "debit", "IMPS", "M19-EXT-DST", "Pass-through debit", True)
    scenarios_meta.append({"scenario_id": "M19-S04", "name": "Rapid pass-through transactions", "expected_outcome": "ALERT", "expected_rules": ["FM-001", "CP-001", "VAL-002"]})

    # 5. M19-S05: Structuring and suspicious transaction bursts
    seed_baseline("M19-S05", "holdout", "M19-ACC-STRUCT", base + timedelta(days=4), ["M19-BOOK-5", "M19-BILL-5"], 420_000)
    t5 = base + timedelta(days=4, hours=3)
    add_tx("M19-S05", "holdout", "M19-ACC-STRUCT", t5, 1_100_000, "debit", "IMPS", "M19-STRUCT-CP", "Burst 1", True)
    add_tx("M19-S05", "holdout", "M19-ACC-STRUCT", t5 + timedelta(minutes=3), 1_450_000, "debit", "IMPS", "M19-STRUCT-CP", "Burst 2", True)
    add_tx("M19-S05", "holdout", "M19-ACC-STRUCT", t5 + timedelta(minutes=7), 1_550_000, "debit", "IMPS", "M19-STRUCT-CP", "Burst 3", True)
    scenarios_meta.append({"scenario_id": "M19-S05", "name": "Structuring and suspicious bursts", "expected_outcome": "EVOLVING_DETECT", "expected_rules": ["VEL-001", "CP-002", "VAL-002"]})

    # 6. M19-S06: Merchant anomalies
    seed_baseline("M19-S06", "holdout", "M19-ACC-MERCH", base + timedelta(days=5), ["M19-SUPER-6"], 150_000)
    t6 = base + timedelta(days=5, hours=2)
    add_tx("M19-S06", "holdout", "M19-ACC-MERCH", t6, 1_300_000, "debit", "POS", "M19-ANOM-MERCH", "Anomalous POS 1", True)
    add_tx("M19-S06", "holdout", "M19-ACC-MERCH", t6 + timedelta(minutes=8), 1_400_000, "debit", "POS", "M19-ANOM-MERCH", "Anomalous POS 2", True)
    scenarios_meta.append({"scenario_id": "M19-S06", "name": "Merchant anomalies", "expected_outcome": "ALERT", "expected_rules": ["VAL-002", "CP-001", "CP-002"]})

    # 7. M19-S07: Suspicious beneficiary changes
    seed_baseline("M19-S07", "holdout", "M19-ACC-BENEF", base + timedelta(days=6), ["M19-TRUSTED-7"], 300_000)
    t7 = base + timedelta(days=6, hours=4)
    add_tx("M19-S07", "holdout", "M19-ACC-BENEF", t7, 2_100_000, "debit", "NEFT", "M19-NEW-BENEF-7", "New beneficiary 1", True)
    add_tx("M19-S07", "holdout", "M19-ACC-BENEF", t7 + timedelta(minutes=10), 2_200_000, "debit", "NEFT", "M19-NEW-BENEF-7", "New beneficiary 2", True)
    scenarios_meta.append({"scenario_id": "M19-S07", "name": "Suspicious beneficiary changes", "expected_outcome": "ALERT", "expected_rules": ["VAL-002", "CP-001", "CP-002"]})

    # 8. M19-S08: Cross-account relationships (shared suspicious beneficiary M19-SHARED-MULE)
    seed_baseline("M19-S08", "holdout", "M19-ACC-CROSS-1", base + timedelta(days=7), ["M19-KNOWN-8A"], 250_000)
    t8 = base + timedelta(days=7, hours=1)
    add_tx("M19-S08", "holdout", "M19-ACC-CROSS-1", t8, 1_800_000, "debit", "IMPS", "M19-SHARED-MULE", "Shared mule tx 1", True)
    add_tx("M19-S08", "holdout", "M19-ACC-CROSS-1", t8 + timedelta(minutes=6), 1_900_000, "debit", "IMPS", "M19-SHARED-MULE", "Shared mule tx 2", True)
    scenarios_meta.append({"scenario_id": "M19-S08", "name": "Cross-account relationships", "expected_outcome": "TRACE+INTEL", "expected_rules": ["VAL-002", "CP-001", "CP-002"]})

    # 9. M19-S09: Benign high-volume transactions (salary + known rent)
    seed_baseline("M19-S09", "holdout", "M19-ACC-BENIGN-HV", base + timedelta(days=8), ["M19-EMPLOYER-9", "M19-LANDLORD-9", "M19-TAX-9"], 800_000, count=10)
    t9 = base + timedelta(days=8, hours=3)
    add_tx("M19-S09", "holdout", "M19-ACC-BENIGN-HV", t9, 2_200_000, "credit", "NEFT", "M19-EMPLOYER-9", "Monthly salary", False)
    add_tx("M19-S09", "holdout", "M19-ACC-BENIGN-HV", t9 + timedelta(hours=2), 1_100_000, "debit", "NEFT", "M19-LANDLORD-9", "Known rent", False)
    scenarios_meta.append({"scenario_id": "M19-S09", "name": "Benign high-volume transactions", "expected_outcome": "NO_ALERT", "expected_rules": []})

    # 10. M19-S10: False-positive challenge scenarios (legitimate retail frequency)
    seed_baseline("M19-S10", "holdout", "M19-ACC-FP-CHAL", base + timedelta(days=9), ["M19-METRO-10", "M19-CAFE-10", "M19-GROC-10"], 150_000, count=10)
    t10 = base + timedelta(days=9, hours=2)
    add_tx("M19-S10", "holdout", "M19-ACC-FP-CHAL", t10, 45_000, "debit", "UPI", "M19-METRO-10", "Metro ride", False)
    add_tx("M19-S10", "holdout", "M19-ACC-FP-CHAL", t10 + timedelta(minutes=20), 65_000, "debit", "UPI", "M19-CAFE-10", "Coffee", False)
    add_tx("M19-S10", "holdout", "M19-ACC-FP-CHAL", t10 + timedelta(hours=1), 120_000, "debit", "UPI", "M19-GROC-10", "Groceries", False)
    scenarios_meta.append({"scenario_id": "M19-S10", "name": "False-positive challenge", "expected_outcome": "NO_ALERT", "expected_rules": []})

    with (OUT_DIR / "transactions.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(
            fh,
            fieldnames=[
                "scenario_id",
                "split",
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

    (OUT_DIR / "ground_truth_labels.json").write_text(json.dumps(labels, indent=2), encoding="utf-8")
    (OUT_DIR / "expected_outcomes.json").write_text(json.dumps(scenarios_meta, indent=2), encoding="utf-8")

    summary = {
        "total_scenarios": len(scenarios_meta),
        "total_transactions": len(records),
        "suspicious_transactions": sum(1 for v in labels.values() if v["is_suspicious"]),
        "benign_transactions": sum(1 for v in labels.values() if not v["is_suspicious"]),
        "accounts": len({str(r["account_key"]) for r in records}),
    }
    (OUT_DIR / "dataset_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    print(json.dumps(generate_all(), indent=2))
