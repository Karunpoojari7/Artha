"""Versioned deterministic fraud detection rules for ARTHA SENTINEL."""

import uuid
from dataclasses import dataclass
from decimal import Decimal

from intelligence.features import FeatureVector, TxnRecord

RULE_SET_VERSION = "rules-0.1.0"


@dataclass(frozen=True)
class RuleDefinition:
    rule_id: str
    version: str
    category: str
    name: str
    description: str
    rationale: str
    severity: str
    thresholds: dict[str, object]


@dataclass(frozen=True)
class RuleFinding:
    rule_id: str
    rule_version: str
    category: str
    severity: str
    score_contribution: Decimal
    title: str
    rationale: str
    details: dict[str, object]
    evidence_refs: list[tuple[uuid.UUID, str]]


RULE_CATALOG: list[RuleDefinition] = [
    RuleDefinition(
        rule_id="VEL-001",
        version="1.0",
        category="velocity",
        name="Rapid Transaction Burst (15m)",
        description="Detects 3 or more transactions within a 15-minute window.",
        rationale="Automated or coerced rapid-fire transfers often cluster within minutes.",
        severity="high",
        thresholds={"min_tx_count_15m": 3},
    ),
    RuleDefinition(
        rule_id="VEL-002",
        version="1.0",
        category="velocity",
        name="Elevated Hourly Frequency (1h)",
        description="Detects 5 or more transactions within a 1-hour window.",
        rationale="Sudden spikes in hourly transaction frequency deviate from normal retail usage.",
        severity="medium",
        thresholds={"min_tx_count_1h": 5},
    ),
    RuleDefinition(
        rule_id="VAL-001",
        version="1.0",
        category="value",
        name="High-Value Outflow",
        description="Flags single debit transactions of ₹50,000 (5,000,000 paise) or above.",
        rationale="High-value outflows carry elevated financial impact if unauthorized.",
        severity="medium",
        thresholds={"min_amount_minor": 5_000_000},
    ),
    RuleDefinition(
        rule_id="VAL-002",
        version="1.0",
        category="value",
        name="Personal Baseline Amount Deviation",
        description="Flags transactions >= 3.0x the account's historical median (when history >= 5).",
        rationale="Adapts to each user's established baseline rather than applying one static threshold.",
        severity="high",
        thresholds={"min_ratio": "3.0", "min_history": 5},
    ),
    RuleDefinition(
        rule_id="CP-001",
        version="1.0",
        category="counterparty",
        name="First-Seen Counterparty High Debit",
        description="Flags debit >= ₹10,000 (1,000,000 paise) to a never-before-seen counterparty.",
        rationale="Social-engineering and mule transfers frequently target newly introduced beneficiaries.",
        severity="medium",
        thresholds={"min_amount_minor": 1_000_000},
    ),
    RuleDefinition(
        rule_id="CP-002",
        version="1.0",
        category="counterparty",
        name="Repeated Transfers to New Counterparty",
        description="Flags 2+ transfers within 24h to a counterparty not seen prior to 24h ago.",
        rationale="Split or repeated transfers to a new beneficiary may indicate structuring or coercion.",
        severity="high",
        thresholds={"min_repeat_24h": 2},
    ),
    RuleDefinition(
        rule_id="CP-003",
        version="1.0",
        category="counterparty",
        name="Unusual Counterparty Concentration",
        description="Flags >= 70% of 7-day activity concentrated on one counterparty (when history >= 5).",
        rationale="Heavy concentration on a single counterparty can indicate pass-through or mule behavior.",
        severity="low",
        thresholds={"min_share_7d": "0.70", "min_distinct_7d": 2},
    ),
    RuleDefinition(
        rule_id="FM-001",
        version="1.0",
        category="fund_movement",
        name="Rapid Pass-Through Movement",
        description="Flags a debit >= 70% of an inflow received within the preceding 30 minutes.",
        rationale="Rapid incoming-then-outgoing movement is characteristic of pass-through/mule flows.",
        severity="high",
        thresholds={"window_minutes": 30, "min_outflow_ratio": "0.70"},
    ),
    RuleDefinition(
        rule_id="FM-002",
        version="1.0",
        category="fund_movement",
        name="High 24h Outflow-to-Inflow Drain",
        description="Flags 24h outflow >= 90% of 24h inflow across 3+ transactions.",
        rationale="Near-complete rapid draining of received funds warrants customer verification.",
        severity="medium",
        thresholds={"min_drain_ratio": "0.90", "min_tx_24h": 3},
    ),
    RuleDefinition(
        rule_id="TIME-001",
        version="1.0",
        category="behavioral_time",
        name="Unusual Late-Night IST Activity",
        description="Flags transactions >= ₹5,000 (500,000 paise) between 00:00 and 04:59 IST.",
        rationale="Late-night high-value activity carries elevated account-takeover risk.",
        severity="low",
        thresholds={"ist_hours": "00:00-04:59", "min_amount_minor": 500_000},
    ),
]


def evaluate_deterministic_rules(
    target: TxnRecord,
    features: FeatureVector,
    thresholds_override: dict[str, dict[str, object]] | None = None,
) -> list[RuleFinding]:
    """Evaluate all active deterministic rules with configurable thresholds."""
    findings: list[RuleFinding] = []
    cfg: dict[str, dict[str, object]] = {r.rule_id: dict(r.thresholds) for r in RULE_CATALOG}
    if thresholds_override:
        for rule_id, overrides in thresholds_override.items():
            if rule_id in cfg:
                cfg[rule_id].update(overrides)

    vel1_min = int(cfg["VEL-001"]["min_tx_count_15m"])
    vel2_min = int(cfg["VEL-002"]["min_tx_count_1h"])
    val1_min = int(cfg["VAL-001"]["min_amount_minor"])
    val2_ratio = Decimal(str(cfg["VAL-002"]["min_ratio"]))
    cp1_min = int(cfg["CP-001"]["min_amount_minor"])
    cp2_min = int(cfg["CP-002"]["min_repeat_24h"])
    cp3_share = Decimal(str(cfg["CP-003"]["min_share_7d"]))
    cp3_distinct = int(cfg["CP-003"]["min_distinct_7d"])
    fm2_ratio = Decimal(str(cfg["FM-002"]["min_drain_ratio"]))
    fm2_min_tx = int(cfg["FM-002"]["min_tx_24h"])
    time1_min = int(cfg["TIME-001"]["min_amount_minor"])

    if features.tx_count_15m >= vel1_min:
        refs = [(target.id, "target_transaction")] + [
            (pid, "velocity_peer") for pid in features.peer_ids_15m
        ]
        findings.append(
            RuleFinding(
                rule_id="VEL-001",
                rule_version="1.0",
                category="velocity",
                severity="high",
                score_contribution=Decimal("22.00"),
                title="Rapid transaction burst within 15 minutes",
                rationale=f"{features.tx_count_15m} transactions occurred within a 15-minute window.",
                details={"tx_count_15m": features.tx_count_15m, "threshold": vel1_min},
                evidence_refs=refs,
            )
        )

    if features.tx_count_1h >= vel2_min:
        refs = [(target.id, "target_transaction")] + [
            (pid, "velocity_peer") for pid in features.peer_ids_1h
        ]
        findings.append(
            RuleFinding(
                rule_id="VEL-002",
                rule_version="1.0",
                category="velocity",
                severity="medium",
                score_contribution=Decimal("12.00"),
                title="Elevated hourly transaction frequency",
                rationale=f"{features.tx_count_1h} transactions occurred within the past hour.",
                details={"tx_count_1h": features.tx_count_1h, "threshold": vel2_min},
                evidence_refs=refs,
            )
        )

    if target.direction == "debit" and target.amount_minor >= val1_min:
        findings.append(
            RuleFinding(
                rule_id="VAL-001",
                rule_version="1.0",
                category="value",
                severity="medium",
                score_contribution=Decimal("15.00"),
                title="High-value debit transfer",
                rationale=f"Debit amount meets or exceeds {val1_min} paise.",
                details={"amount_minor": target.amount_minor, "threshold": val1_min},
                evidence_refs=[(target.id, "target_transaction")],
            )
        )

    if features.has_sufficient_history and features.amount_to_median_ratio >= val2_ratio:
        findings.append(
            RuleFinding(
                rule_id="VAL-002",
                rule_version="1.0",
                category="value",
                severity="high",
                score_contribution=Decimal("20.00"),
                title="Unusual amount compared with personal baseline",
                rationale=(
                    f"Transaction is {features.amount_to_median_ratio}x the account's historical "
                    f"median ({features.median_amount_minor} paise)."
                ),
                details={
                    "amount_to_median_ratio": str(features.amount_to_median_ratio),
                    "median_amount_minor": features.median_amount_minor,
                    "threshold": str(val2_ratio),
                },
                evidence_refs=[(target.id, "target_transaction")],
            )
        )

    if features.new_counterparty_flag and target.direction == "debit" and target.amount_minor >= cp1_min:
        findings.append(
            RuleFinding(
                rule_id="CP-001",
                rule_version="1.0",
                category="counterparty",
                severity="medium",
                score_contribution=Decimal("15.00"),
                title="First-seen counterparty on significant debit",
                rationale="Counterparty has not appeared in available prior account history.",
                details={"counterparty": target.counterparty, "amount_minor": target.amount_minor},
                evidence_refs=[(target.id, "target_transaction")],
            )
        )

    if features.new_counterparty_24h_count >= cp2_min:
        refs = [(target.id, "target_transaction")] + [
            (pid, "counterparty_repeat_peer") for pid in features.same_counterparty_24h_ids
        ]
        findings.append(
            RuleFinding(
                rule_id="CP-002",
                rule_version="1.0",
                category="counterparty",
                severity="high",
                score_contribution=Decimal("18.00"),
                title="Repeated transfers to newly introduced counterparty",
                rationale=(
                    f"{features.new_counterparty_24h_count} transfers within 24h to a newly "
                    "introduced counterparty."
                ),
                details={"repeat_count_24h": features.new_counterparty_24h_count, "threshold": cp2_min},
                evidence_refs=refs,
            )
        )

    if (
        features.has_sufficient_history
        and features.distinct_counterparties_7d >= cp3_distinct
        and features.top_counterparty_share_7d >= cp3_share
    ):
        findings.append(
            RuleFinding(
                rule_id="CP-003",
                rule_version="1.0",
                category="counterparty",
                severity="low",
                score_contribution=Decimal("8.00"),
                title="High 7-day counterparty concentration",
                rationale=(
                    f"Top counterparty accounts for {features.top_counterparty_share_7d * 100:.1f}% "
                    "of 7-day activity."
                ),
                details={"top_counterparty_share_7d": str(features.top_counterparty_share_7d)},
                evidence_refs=[(target.id, "target_transaction")],
            )
        )

    if features.rapid_pass_through_flag:
        refs = [(target.id, "target_transaction")] + [
            (pid, "pass_through_inflow") for pid in features.pass_through_inflow_ids
        ]
        findings.append(
            RuleFinding(
                rule_id="FM-001",
                rule_version="1.0",
                category="fund_movement",
                severity="high",
                score_contribution=Decimal("25.00"),
                title="Rapid incoming-to-outgoing pass-through pattern",
                rationale="Outgoing debit is >= 70% of funds received within the prior 30 minutes.",
                details={"amount_minor": target.amount_minor},
                evidence_refs=refs,
            )
        )

    if (
        features.tx_count_24h >= fm2_min_tx
        and features.total_inflow_24h_minor > 0
        and Decimal(features.total_outflow_24h_minor)
        >= Decimal(features.total_inflow_24h_minor) * fm2_ratio
    ):
        findings.append(
            RuleFinding(
                rule_id="FM-002",
                rule_version="1.0",
                category="fund_movement",
                severity="medium",
                score_contribution=Decimal("10.00"),
                title="High 24-hour outflow relative to inflow",
                rationale="24-hour outgoing volume is >= 90% of incoming volume.",
                details={
                    "total_inflow_24h_minor": features.total_inflow_24h_minor,
                    "total_outflow_24h_minor": features.total_outflow_24h_minor,
                },
                evidence_refs=[(target.id, "target_transaction")],
            )
        )

    if features.unusual_hour_flag and target.amount_minor >= time1_min:
        findings.append(
            RuleFinding(
                rule_id="TIME-001",
                rule_version="1.0",
                category="behavioral_time",
                severity="low",
                score_contribution=Decimal("10.00"),
                title="Significant transaction during late-night IST hours",
                rationale=f"Transaction occurred at {features.hour_of_day_ist:02d}:xx IST.",
                details={"hour_of_day_ist": features.hour_of_day_ist, "threshold": time1_min},
                evidence_refs=[(target.id, "target_transaction")],
            )
        )

    return findings
