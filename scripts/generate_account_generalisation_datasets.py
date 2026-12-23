"""Generate account-disjoint synthetic datasets for Milestone 13.3 generalisation testing.

Strictly separates Tuning, Validation, and Final Holdout at the ACCOUNT level so no
account history or template leaks across splits.
"""

from __future__ import annotations

import csv
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

OUT_DIR = Path(__file__).resolve().parents[1] / "datasets" / "temporal_generalisation"


def _iso(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def generate_all() -> dict[str, object]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, object]] = []
    labels: dict[str, dict[str, object]] = {}
    seq = 1

    def add_tx(
        split: str,
        account_key: str,
        dt: datetime,
        amount_minor: int,
        direction: str,
        tx_type: str,
        counterparty: str,
        description: str,
        is_suspicious: bool,
        scenario: str,
    ) -> None:
        nonlocal seq
        tx_ref = f"TG-TX-{seq:05d}"
        seq += 1
        records.append(
            {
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
            "split": split,
            "account_key": account_key,
            "is_suspicious": is_suspicious,
            "scenario": scenario,
        }

    def seed_account(
        split: str,
        account_key: str,
        anchor: datetime,
        cps: list[str],
        base_amt: int,
        count: int = 10,
    ) -> None:
        t0 = anchor - timedelta(days=count + 2)
        for i in range(count):
            add_tx(
                split,
                account_key,
                t0 + timedelta(days=i, hours=(i % 3)),
                base_amt + (i * 10_000),
                "debit" if i % 4 != 0 else "credit",
                "UPI",
                cps[i % len(cps)],
                f"Historical baseline {i + 1}",
                False,
                "baseline_history",
            )

    def build_split(split: str, day_offset: int, tag: str) -> None:
        anchor = datetime(2026, 6, 1 + day_offset, 7, 0, 0, tzinfo=UTC)

        # 1. Rapid burst account (burst onset + follow-ons within 15m)
        acc1 = f"TG-{tag}-BURST"
        seed_account(split, acc1, anchor, [f"{tag}-GROC", f"{tag}-UTIL", f"{tag}-PAY"], 420_000)
        add_tx(split, acc1, anchor + timedelta(minutes=0), 1_150_000, "debit", "IMPS", f"{tag}-MULE-1", "Burst onset", True, "rapid_burst")
        add_tx(split, acc1, anchor + timedelta(minutes=5), 1_250_000, "debit", "IMPS", f"{tag}-MULE-1", "Burst 2", True, "rapid_burst")
        add_tx(split, acc1, anchor + timedelta(minutes=11), 1_350_000, "debit", "IMPS", f"{tag}-MULE-1", "Burst 3", True, "rapid_burst")

        # 2. Rapid pass-through + delayed high-value drain
        acc2 = f"TG-{tag}-PASS"
        seed_account(split, acc2, anchor + timedelta(days=1), [f"{tag}-RENT", f"{tag}-CAFE"], 220_000)
        t_in = anchor + timedelta(days=1, hours=2)
        add_tx(split, acc2, t_in, 4_800_000, "credit", "NEFT", f"{tag}-HUB-IN", "Incoming credit", False, "benign_inflow")
        add_tx(split, acc2, t_in + timedelta(minutes=14), 3_900_000, "debit", "IMPS", f"{tag}-OFFSHORE", "Rapid pass-through", True, "pass_through")
        add_tx(split, acc2, t_in + timedelta(hours=3), 5_400_000, "debit", "RTGS", f"{tag}-SHELL", "Delayed drain", True, "pass_through")

        # 3. Late-night IST ATO burst (19:45 UTC = 01:15 IST)
        acc3 = f"TG-{tag}-ATO"
        seed_account(split, acc3, anchor + timedelta(days=2), [f"{tag}-MART", f"{tag}-FUEL"], 470_000)
        t_ato = datetime(anchor.year, anchor.month, anchor.day, 19, 45, 0, tzinfo=UTC) + timedelta(days=2)
        add_tx(split, acc3, t_ato, 1_100_000, "debit", "UPI", f"{tag}-ATO-CP", "Night burst 1", True, "late_night_ato")
        add_tx(split, acc3, t_ato + timedelta(minutes=6), 1_550_000, "debit", "UPI", f"{tag}-ATO-CP", "Night burst 2", True, "late_night_ato")
        add_tx(split, acc3, t_ato + timedelta(minutes=12), 1_650_000, "debit", "UPI", f"{tag}-ATO-CP", "Night burst 3", True, "late_night_ato")

        # 4. Benign high-frequency retail + legitimate high-value known vendor/salary
        acc4 = f"TG-{tag}-BENIGN"
        seed_account(split, acc4, anchor + timedelta(days=3), [f"{tag}-SALARY", f"{tag}-LANDLORD", f"{tag}-SHOP"], 600_000, count=12)
        t_b = anchor + timedelta(days=3, hours=3)
        add_tx(split, acc4, t_b, 95_000, "debit", "UPI", f"{tag}-SHOP", "Retail 1", False, "benign_high_freq")
        add_tx(split, acc4, t_b + timedelta(minutes=25), 110_000, "debit", "UPI", f"{tag}-SHOP", "Retail 2", False, "benign_high_freq")
        add_tx(split, acc4, t_b + timedelta(hours=2), 1_200_000, "debit", "NEFT", f"{tag}-LANDLORD", "Known rent", False, "benign_high_value")
        add_tx(split, acc4, t_b + timedelta(days=1), 1_500_000, "credit", "NEFT", f"{tag}-SALARY", "Salary credit", False, "benign_salary")

    build_split("tuning", 0, "TUNE")
    build_split("validation", 8, "VAL")
    build_split("holdout", 16, "HOLD")

    tx_path = OUT_DIR / "transactions.csv"
    with tx_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(
            fh,
            fieldnames=[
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

    summary: dict[str, object] = {
        "total_transactions": len(records),
        "total_accounts": len({str(r["account_key"]) for r in records}),
        "splits": {},
    }
    for sp in ("tuning", "validation", "holdout"):
        sp_rows = [r for r in records if r["split"] == sp]
        sp_susp = sum(1 for r in sp_rows if labels[str(r["tx_ref"])]["is_suspicious"])
        summary["splits"][sp] = {
            "accounts": sorted({str(r["account_key"]) for r in sp_rows}),
            "total": len(sp_rows),
            "suspicious": sp_susp,
            "benign": len(sp_rows) - sp_susp,
        }
    (OUT_DIR / "dataset_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    print(json.dumps(generate_all(), indent=2))
