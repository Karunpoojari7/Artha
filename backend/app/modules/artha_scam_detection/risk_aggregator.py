"""Unified evidence-based risk aggregation with deduplication, conflict detection, and RiskPolicy."""

from __future__ import annotations

from dataclasses import dataclass

_SEVERITY_RANK = {"critical": 4, "high": 3, "medium": 2, "low": 1}


@dataclass(frozen=True)
class RiskPolicy:
    critical_threshold: int = 75
    high_threshold: int = 50
    medium_threshold: int = 25
    confirmed_intel_floor: int = 75
    max_url_group_weight: int = 65
    max_message_group_weight: int = 70
    max_ml_contribution: int = 22


DEFAULT_RISK_POLICY = RiskPolicy()


@dataclass(frozen=True)
class EvidenceItem:
    code: str
    category: str
    severity: str
    title: str
    evidence: str
    weight: int
    rule_version: str = "m1-rules-2026.12"


@dataclass(frozen=True)
class AggregatedRisk:
    risk_score: int
    risk_level: str  # low | medium | high | critical | inconclusive
    classification: str  # MALICIOUS | SUSPICIOUS | NO_KNOWN_THREATS_DETECTED | INCONCLUSIVE
    confidence: float
    uncertainty_state: str  # sufficient_evidence | insufficient_evidence | conflicting_signals | provider_degraded
    scam_category: str
    reason_codes: tuple[str, ...]
    prioritized_evidence: tuple[EvidenceItem, ...]


def derive_classification(risk_level: str, uncertainty_state: str) -> str:
    """Map risk level and uncertainty state to the four explicit ARTHA classifications."""
    lvl = risk_level.lower()
    if lvl in {"critical", "high"}:
        return "MALICIOUS"
    if lvl == "medium" or uncertainty_state == "conflicting_signals":
        return "SUSPICIOUS"
    if lvl == "inconclusive" or uncertainty_state == "provider_degraded":
        return "INCONCLUSIVE"
    return "NO_KNOWN_THREATS_DETECTED"


def deduplicate_and_prioritize(evidence_items: list[EvidenceItem]) -> list[EvidenceItem]:
    """Keep highest-weight instance per rule code and sort deterministically by severity & weight."""
    best_by_code: dict[str, EvidenceItem] = {}
    for item in evidence_items:
        prev = best_by_code.get(item.code)
        if prev is None or item.weight > prev.weight:
            best_by_code[item.code] = item

    return sorted(
        best_by_code.values(),
        key=lambda e: (-_SEVERITY_RANK.get(e.severity, 0), -e.weight, e.code),
    )


def aggregate_risk(
    *,
    evidence_items: list[EvidenceItem],
    ml_probability: float | None,
    threat_intel_matches: int,
    threat_intel_status: str,
    scam_category: str,
    input_length: int,
    policy: RiskPolicy = DEFAULT_RISK_POLICY,
) -> AggregatedRisk:
    """Fuse deduplicated rules, threat-intel hits, and ML signal without double-counting."""
    prioritized = deduplicate_and_prioritize(evidence_items)
    reason_codes = tuple(e.code for e in prioritized)

    url_weight = min(
        policy.max_url_group_weight,
        sum(e.weight for e in prioritized if e.category in {"url_lexical", "embedded_url"}),
    )
    msg_weight = min(
        policy.max_message_group_weight,
        sum(e.weight for e in prioritized if e.category == "message_text"),
    )
    rule_score = min(85, url_weight + msg_weight)
    intel_boost = 45 if threat_intel_matches > 0 else 0

    # Reduce overlapping ML contribution when strong deterministic rules already fired in same input.
    if ml_probability is None:
        ml_boost = 0
    elif rule_score >= 30:
        ml_boost = round(ml_probability * (policy.max_ml_contribution * 0.5))
    else:
        ml_boost = round(ml_probability * policy.max_ml_contribution)

    raw_score = min(100, rule_score + intel_boost + ml_boost)

    has_critical_rule = any(item.severity == "critical" for item in prioritized)
    if threat_intel_matches > 0:
        raw_score = max(raw_score, policy.confirmed_intel_floor)
    elif has_critical_rule and raw_score >= 65:
        raw_score = max(raw_score, policy.critical_threshold)

    # Honest inconclusive state when input is very short and no indicators matched.
    if not prioritized and threat_intel_matches == 0 and (input_length < 12 or ml_probability is None):
        return AggregatedRisk(
            risk_score=raw_score,
            risk_level="inconclusive",
            classification="INCONCLUSIVE",
            confidence=0.35,
            uncertainty_state="insufficient_evidence",
            scam_category=scam_category,
            reason_codes=reason_codes,
            prioritized_evidence=tuple(prioritized),
        )

    # Conflict detection: strong ML disagreement with rules/intel
    has_conflict = bool(
        (ml_probability is not None and ml_probability >= 0.8 and not prioritized and threat_intel_matches == 0)
        or (ml_probability is not None and ml_probability <= 0.15 and (has_critical_rule or threat_intel_matches > 0))
    )

    if raw_score >= policy.critical_threshold:
        level = "critical"
        conf = 0.92 if (threat_intel_matches > 0 or has_critical_rule) else 0.84
    elif raw_score >= policy.high_threshold:
        level = "high"
        conf = 0.82
    elif raw_score >= policy.medium_threshold:
        level = "medium"
        conf = 0.72
    else:
        level = "low"
        conf = 0.62 if threat_intel_status == "completed" else 0.50

    if has_conflict:
        conf = min(conf, 0.58)
        uncertainty = "conflicting_signals"
    elif threat_intel_status in {"degraded", "unavailable"}:
        conf = min(conf, 0.65)
        uncertainty = "provider_degraded"
    else:
        uncertainty = "sufficient_evidence"

    return AggregatedRisk(
        risk_score=raw_score,
        risk_level=level,
        classification=derive_classification(level, uncertainty),
        confidence=round(conf, 2),
        uncertainty_state=uncertainty,
        scam_category=scam_category,
        reason_codes=reason_codes,
        prioritized_evidence=tuple(prioritized),
    )
