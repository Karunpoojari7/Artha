"""Transparent investigative-lead prioritization scoring for ARTHA INTEL."""

from __future__ import annotations

SCORING_VERSION = "intel-score-v1.0"


def compute_intel_priority_score(
    *,
    base_weight: int,
    unique_transaction_count: int,
    corroborated_modules_count: int,
    deduplicated_exposure_minor: int,
) -> tuple[int, dict[str, object]]:
    """
    Compute deterministic investigative-lead priority score (0-100).
    Explicitly separate from SENTINEL risk score; NOT a calibrated probability of fraud.
    """
    evidence_bonus = min(unique_transaction_count * 4, 20)
    corroboration_bonus = min(corroborated_modules_count * 10, 25)
    # Exposure tier in integer paise (1,000,000 = INR 10,000; 10,000,000 = INR 100,000)
    if deduplicated_exposure_minor >= 10_000_000:
        exposure_bonus = 20
    elif deduplicated_exposure_minor >= 2_500_000:
        exposure_bonus = 12
    elif deduplicated_exposure_minor >= 500_000:
        exposure_bonus = 6
    else:
        exposure_bonus = 0

    raw_total = base_weight + evidence_bonus + corroboration_bonus + exposure_bonus
    bounded = max(0, min(100, raw_total))
    breakdown: dict[str, object] = {
        "scoring_version": SCORING_VERSION,
        "score_semantics": "investigative_lead_priority_not_fraud_probability",
        "base_pattern_weight": base_weight,
        "evidence_volume_bonus": evidence_bonus,
        "cross_module_corroboration_bonus": corroboration_bonus,
        "deduplicated_exposure_bonus": exposure_bonus,
        "final_intel_score": bounded,
    }
    return bounded, breakdown
