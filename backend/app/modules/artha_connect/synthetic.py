"""Synthetic Indian banking and UPI transaction generator (non-live test data only)."""

import random
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta


@dataclass
class SyntheticTxnSpec:
    provider_transaction_id: str
    amount_minor: int
    direction: str
    transaction_type: str
    counterparty: str
    upi_reference: str | None
    merchant_name: str | None
    merchant_category: str | None
    description: str
    occurred_at: datetime
    raw_payload: dict[str, object]


_NORMAL_TEMPLATES: list[tuple[str, str, str, str, str | None, str | None, tuple[int, int]]] = [
    ("debit", "UPI", "grocery_mart@okaxis", "FreshMart Kirana", "groceries", "UPI/GROCERY/POS", (15000, 185000)),
    ("debit", "UPI", "metro_rail@okicici", "Metro Transit", "transport", "UPI/METRO/RECHARGE", (5000, 50000)),
    ("debit", "POS", "FUEL_STATION_IN", "Highway Fuel Point", "fuel", "POS/FUEL/CARD", (50000, 350000)),
    ("debit", "ATM", "ATM_CASH_WDL", None, "cash", "ATM/CASH/WITHDRAWAL", (100000, 500000)),
    ("debit", "IMPS", "landlord_rent_tok", None, "rent", "IMPS/MONTHLY/RENT", (1200000, 2500000)),
    ("credit", "NEFT", "employer_payroll_tok", None, "salary", "NEFT/SALARY/CREDIT", (4500000, 9500000)),
    ("debit", "MERCHANT", "pharmacy_care@ybl", "CityCare Pharmacy", "healthcare", "UPI/PHARMACY/MED", (25000, 220000)),
    ("credit", "RTGS", "treasury_settlement_tok", None, "settlement", "RTGS/SETTLEMENT/IN", (20000000, 35000000)),
    ("debit", "BANK_TRANSFER", "utility_power_tok", "State Power Grid", "utilities", "TRANSFER/ELECTRICITY", (85000, 420000)),
]


def generate_synthetic_transactions(
    *,
    count: int = 20,
    include_suspicious_patterns: bool = True,
    seed: int = 42,
) -> list[SyntheticTxnSpec]:
    """Generate deterministic synthetic Indian payment events for testing and demos."""
    rng = random.Random(seed)
    base_time = datetime.now(UTC) - timedelta(days=7)
    specs: list[SyntheticTxnSpec] = []

    suspicious_slots = 4 if include_suspicious_patterns and count >= 8 else 0
    normal_count = count - suspicious_slots

    for i in range(normal_count):
        direction, txn_type, counterparty, merchant, category, desc, (low, high) = rng.choice(
            _NORMAL_TEMPLATES
        )
        amount_minor = rng.randrange(low, high + 1, 100)
        occurred_at = base_time + timedelta(hours=i * 3, minutes=rng.randint(0, 55))
        prov_id = f"syn_{seed}_{i:04d}_{uuid.uuid5(uuid.NAMESPACE_DNS, f'{seed}-{i}').hex[:8]}"
        upi_ref = f"UPI{rng.randint(100000000000, 999999999999)}" if txn_type in {"UPI", "MERCHANT"} else None
        raw_payload: dict[str, object] = {
            "synthetic": True,
            "provider": "demo_synthetic",
            "provider_transaction_id": prov_id,
            "amount_minor": amount_minor,
            "currency": "INR",
            "direction": direction,
            "transaction_type": txn_type,
            "counterparty": counterparty,
            "upi_reference": upi_ref,
            "occurred_at": occurred_at.isoformat(),
        }
        specs.append(
            SyntheticTxnSpec(
                provider_transaction_id=prov_id,
                amount_minor=amount_minor,
                direction=direction,
                transaction_type=txn_type,
                counterparty=counterparty,
                upi_reference=upi_ref,
                merchant_name=merchant,
                merchant_category=category,
                description=desc,
                occurred_at=occurred_at,
                raw_payload=raw_payload,
            )
        )

    if suspicious_slots > 0:
        burst_start = datetime.now(UTC) - timedelta(hours=2)
        suspicious_defs = [
            ("debit", "UPI", "unknown_mule_01@okhdfcbank", 4950000, "UPI/RAPID/BURST_1", burst_start),
            ("debit", "UPI", "unknown_mule_01@okhdfcbank", 4950000, "UPI/RAPID/BURST_2", burst_start + timedelta(minutes=2)),
            ("debit", "IMPS", "new_beneficiary_offshore_tok", 14500000, "IMPS/HIGH_VALUE/FIRST_SEEN", burst_start + timedelta(minutes=5)),
            ("debit", "ATM", "ATM_NIGHT_REMOTE_09", 2000000, "ATM/UNUSUAL_HOUR/WDL", burst_start + timedelta(minutes=12)),
        ]
        for idx, (direction, txn_type, counterparty, amount_minor, desc, ts) in enumerate(
            suspicious_defs
        ):
            prov_id = f"syn_sus_{seed}_{idx:02d}_{uuid.uuid5(uuid.NAMESPACE_DNS, f'sus-{seed}-{idx}').hex[:8]}"
            upi_ref = f"UPI{900000000000 + seed + idx}" if txn_type == "UPI" else None
            specs.append(
                SyntheticTxnSpec(
                    provider_transaction_id=prov_id,
                    amount_minor=amount_minor,
                    direction=direction,
                    transaction_type=txn_type,
                    counterparty=counterparty,
                    upi_reference=upi_ref,
                    merchant_name=None,
                    merchant_category="unclassified",
                    description=desc,
                    occurred_at=ts,
                    raw_payload={
                        "synthetic": True,
                        "pattern": "suspicious_test_scenario",
                        "provider_transaction_id": prov_id,
                        "amount_minor": amount_minor,
                        "direction": direction,
                        "transaction_type": txn_type,
                        "occurred_at": ts.isoformat(),
                    },
                )
            )

    specs.sort(key=lambda s: s.occurred_at)
    return specs
