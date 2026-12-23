"""Deterministic correlation, severity, priority scoring, and lifecycle state machine."""

from decimal import ROUND_HALF_UP, Decimal

CORRELATION_VERSION = "corr-0.1.0"

OPEN_ALERT_STATUSES = {"NEW", "ACKNOWLEDGED", "IN_REVIEW", "ESCALATED"}

ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "NEW": {"ACKNOWLEDGED", "IN_REVIEW", "ESCALATED"},
    "ACKNOWLEDGED": {"IN_REVIEW", "ESCALATED", "RESOLVED", "DISMISSED"},
    "IN_REVIEW": {"ESCALATED", "RESOLVED", "DISMISSED"},
    "ESCALATED": {"IN_REVIEW", "RESOLVED", "DISMISSED"},
    "RESOLVED": {"IN_REVIEW"},
    "DISMISSED": {"IN_REVIEW"},
}

SEVERITY_RANK: dict[str, int] = {
    "INFORMATIONAL": 1,
    "LOW": 2,
    "MEDIUM": 3,
    "HIGH": 4,
    "CRITICAL": 5,
}

SEVERITY_BASE_PRIORITY: dict[str, Decimal] = {
    "CRITICAL": Decimal("82.00"),
    "HIGH": Decimal("65.00"),
    "MEDIUM": Decimal("45.00"),
    "LOW": Decimal("25.00"),
    "INFORMATIONAL": Decimal("10.00"),
}


def max_severity(sev_a: str, sev_b: str) -> str:
    return sev_a if SEVERITY_RANK.get(sev_a, 0) >= SEVERITY_RANK.get(sev_b, 0) else sev_b


def severity_from_sentinel(score: Decimal) -> str:
    if score >= Decimal("85.00"):
        return "CRITICAL"
    if score >= Decimal("70.00"):
        return "HIGH"
    if score >= Decimal("35.00"):
        return "MEDIUM"
    if score > Decimal("0.00"):
        return "LOW"
    return "INFORMATIONAL"


def compute_operational_priority(
    severity: str,
    *,
    finding_count: int,
    exposure_minor: int,
    age_hours: int = 0,
) -> tuple[Decimal, str]:
    """Compute operational triage priority (0-100) separate from SENTINEL risk score."""
    base = SEVERITY_BASE_PRIORITY.get(severity, Decimal("45.00"))
    finding_bonus = min(Decimal("12.00"), Decimal(max(0, finding_count - 1)) * Decimal("4.00"))

    exposure_bonus = Decimal("0.00")
    if exposure_minor >= 10_000_000:  # >= ₹1,00,000
        exposure_bonus = Decimal("8.00")
    elif exposure_minor >= 2_500_000:  # >= ₹25,000
        exposure_bonus = Decimal("4.00")

    age_bonus = min(Decimal("5.00"), Decimal(max(0, age_hours // 6)))

    total = min(
        Decimal("100.00"),
        (base + finding_bonus + exposure_bonus + age_bonus).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        ),
    )
    if total >= Decimal("80.00"):
        level = "P1"
    elif total >= Decimal("60.00"):
        level = "P2"
    elif total >= Decimal("35.00"):
        level = "P3"
    else:
        level = "P4"
    return total, level


def is_valid_transition(from_status: str, to_status: str) -> bool:
    return to_status in ALLOWED_TRANSITIONS.get(from_status, set())
