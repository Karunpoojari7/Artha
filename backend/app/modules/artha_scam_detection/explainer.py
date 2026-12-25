"""Fixed-template, evidence-backed explanation, uncertainty statement, and safe next-action generator."""

from __future__ import annotations

from dataclasses import dataclass

from app.modules.artha_scam_detection.risk_aggregator import AggregatedRisk, EvidenceItem


@dataclass(frozen=True)
class RecommendedAction:
    priority: int
    action_code: str
    label: str
    details: str


def build_uncertainty_statement(
    *,
    assessment: AggregatedRisk,
    threat_intel_status: str,
    ml_status: str,
) -> str:
    """Explicitly state what the engine cannot determine."""
    notes: list[str] = []
    if assessment.uncertainty_state == "insufficient_evidence":
        notes.append("Input length or context is insufficient for a conclusive assessment.")
    if assessment.uncertainty_state == "conflicting_signals":
        notes.append("Rule indicators and statistical ML signals partially disagree; treat with caution.")
    if threat_intel_status in {"degraded", "unavailable", "skipped"}:
        notes.append(
            f"External threat-intelligence lookup is {threat_intel_status}; live feed coverage is not guaranteed."
        )
    if ml_status != "ready":
        notes.append(f"ML classifier is in '{ml_status}' mode; assessment relies on deterministic rules.")
    notes.append(
        "The backend does not visit submitted URLs or inspect live page contents; absence of a match does not prove safety."
    )
    return " ".join(notes)


def build_explanation_and_actions(
    *,
    assessment: AggregatedRisk,
    evidence_items: list[EvidenceItem],
    has_url: bool,
    threat_intel_status: str = "completed",
    ml_status: str = "ready",
) -> tuple[str, list[RecommendedAction], str]:
    """Generate structured explanation, safe next actions, and explicit uncertainty statement."""
    prioritized = list(assessment.prioritized_evidence) or evidence_items
    uncertainty_statement = build_uncertainty_statement(
        assessment=assessment,
        threat_intel_status=threat_intel_status,
        ml_status=ml_status,
    )

    if assessment.risk_level in {"critical", "high"}:
        top_titles = "; ".join(item.title for item in prioritized[:3]) or "multiple high-risk signals"
        summary = (
            f"Detected {assessment.risk_level.upper()} scam indicators (score {assessment.risk_score}/100): "
            f"{top_titles}. These signals matter because they match known phishing, impersonation, or credential-theft patterns."
        )
        actions = [
            RecommendedAction(
                priority=1,
                action_code="DO_NOT_INTERACT",
                label="Do not click links, install apps, or share OTP/PIN",
                details="Legitimate banks, RBI, NPCI, and government agencies never ask for OTP, UPI PIN, CVV, or remote-access apps.",
            ),
            RecommendedAction(
                priority=2,
                action_code="VERIFY_OFFICIAL_CHANNEL",
                label="Verify independently via official app or helpline",
                details="Open your official bank app directly or call the helpline printed on your card.",
            ),
            RecommendedAction(
                priority=3,
                action_code="REPORT_CYBERCRIME",
                label="Report suspicious financial fraud",
                details="If money or credentials were exposed, immediately call 1930 or report at cybercrime.gov.in and freeze your account.",
            ),
        ]
        return summary, actions, uncertainty_statement

    if assessment.risk_level == "medium":
        top_titles = "; ".join(item.title for item in prioritized[:2]) or "moderate warning signals"
        summary = (
            f"Detected suspicious indicators (score {assessment.risk_score}/100): {top_titles}. "
            "This matters because obfuscated or unverified links/messages require independent verification before acting."
        )
        actions = [
            RecommendedAction(
                priority=1,
                action_code="VERIFY_SENDER",
                label="Verify the sender through an independent channel",
                details="Do not rely on phone numbers or links inside the message itself.",
            ),
            RecommendedAction(
                priority=2,
                action_code="CHECK_DOMAIN_CAREFULLY",
                label="Inspect the exact domain before signing in" if has_url else "Avoid sharing personal details",
                details="Check for spelling changes or lookalike domains before entering any information.",
            ),
        ]
        return summary, actions, uncertainty_statement

    if assessment.risk_level == "inconclusive":
        summary = (
            "Inconclusive assessment: insufficient evidence to determine whether this content is safe or malicious. "
            "No confirmed threats were matched, but absence of a match does not guarantee safety."
        )
        actions = [
            RecommendedAction(
                priority=1,
                action_code="EXERCISE_CAUTION",
                label="Submit full context or verify independently",
                details="Provide the complete message or verify directly with the supposed organization before taking action.",
            ),
        ]
        return summary, actions, uncertainty_statement

    summary = (
        f"No strong scam indicators detected offline (score {assessment.risk_score}/100). "
        "Note: absence of detected threats does not guarantee safety; always verify unexpected requests."
    )
    actions = [
        RecommendedAction(
            priority=1,
            action_code="STANDARD_CAUTION",
            label="Maintain standard security hygiene",
            details="Never share OTPs, UPI PINs, or passwords even if a message or link appears normal.",
        ),
    ]
    return summary, actions, uncertainty_statement
