"""Stage 07 tests: RiskPolicy, anti-double-counting, conflict detection, and explainability."""

from __future__ import annotations

from app.modules.artha_scam_detection.explainer import build_explanation_and_actions
from app.modules.artha_scam_detection.risk_aggregator import (
    EvidenceItem,
    aggregate_risk,
)


def test_overlapping_repeated_signals_are_deduplicated():
    ev_single = [
        EvidenceItem(
            code="SENSITIVE_LURE_KEYWORDS",
            category="embedded_url",
            severity="medium",
            title="Phishing lure keywords",
            evidence="kyc",
            weight=15,
        )
    ]
    ev_repeated = ev_single * 5
    res1 = aggregate_risk(
        evidence_items=ev_single,
        ml_probability=0.3,
        threat_intel_matches=0,
        threat_intel_status="completed",
        scam_category="kyc_phishing",
        input_length=50,
    )
    res5 = aggregate_risk(
        evidence_items=ev_repeated,
        ml_probability=0.3,
        threat_intel_matches=0,
        threat_intel_status="completed",
        scam_category="kyc_phishing",
        input_length=50,
    )
    assert res1.risk_score == res5.risk_score
    assert res5.reason_codes == ("SENSITIVE_LURE_KEYWORDS",)


def test_conflicting_signals_and_confirmed_intel_policy():
    # High ML (0.90) with zero rules & zero intel -> conflicting_signals
    conflict = aggregate_risk(
        evidence_items=[],
        ml_probability=0.90,
        threat_intel_matches=0,
        threat_intel_status="completed",
        scam_category="unclassified",
        input_length=60,
    )
    assert conflict.uncertainty_state == "conflicting_signals"
    assert conflict.confidence <= 0.58

    # Confirmed threat intel cannot be overridden by low ML (0.05)
    intel_hit = aggregate_risk(
        evidence_items=[],
        ml_probability=0.05,
        threat_intel_matches=1,
        threat_intel_status="completed",
        scam_category="credential_phishing",
        input_length=40,
    )
    assert intel_hit.risk_level == "critical"
    assert intel_hit.risk_score >= 75
    assert intel_hit.uncertainty_state == "conflicting_signals"


def test_insufficient_evidence_missing_ml_provider_outage_and_low_risk():
    # Insufficient evidence -> inconclusive
    inc = aggregate_risk(
        evidence_items=[],
        ml_probability=None,
        threat_intel_matches=0,
        threat_intel_status="completed",
        scam_category="unclassified",
        input_length=5,
    )
    assert inc.risk_level == "inconclusive"
    assert inc.uncertainty_state == "insufficient_evidence"

    # Provider outage + missing ML -> provider_degraded + explicit uncertainty statement
    outage = aggregate_risk(
        evidence_items=[
            EvidenceItem(
                code="URGENCY_PRESSURE",
                category="message_text",
                severity="medium",
                title="Urgency pressure",
                evidence="urgent",
                weight=14,
            )
        ],
        ml_probability=None,
        threat_intel_matches=0,
        threat_intel_status="unavailable",
        scam_category="social_engineering",
        input_length=45,
    )
    assert outage.uncertainty_state == "provider_degraded"
    summary, actions, unc = build_explanation_and_actions(
        assessment=outage,
        evidence_items=list(outage.prioritized_evidence),
        has_url=False,
        threat_intel_status="unavailable",
        ml_status="fallback_model_error",
    )
    assert "unavailable" in unc
    assert "fallback_model_error" in unc
    assert "does not prove safety" in unc
    assert len(actions) >= 1
    assert summary

    # Deterministic repeatability for identical inputs
    outage_repeat = aggregate_risk(
        evidence_items=[
            EvidenceItem(
                code="URGENCY_PRESSURE",
                category="message_text",
                severity="medium",
                title="Urgency pressure",
                evidence="urgent",
                weight=14,
            )
        ],
        ml_probability=None,
        threat_intel_matches=0,
        threat_intel_status="unavailable",
        scam_category="social_engineering",
        input_length=45,
    )
    assert outage == outage_repeat
