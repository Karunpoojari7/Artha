"""Case lifecycle state machine, conclusion categories, and official India reporting guidance."""

CASE_ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "OPEN": {"ASSIGNED", "IN_PROGRESS", "ESCALATED"},
    "ASSIGNED": {"IN_PROGRESS", "PENDING_REVIEW", "ESCALATED"},
    "IN_PROGRESS": {"PENDING_REVIEW", "ESCALATED", "RESOLVED"},
    "PENDING_REVIEW": {"IN_PROGRESS", "ESCALATED", "RESOLVED", "CLOSED"},
    "ESCALATED": {"IN_PROGRESS", "PENDING_REVIEW", "RESOLVED"},
    "RESOLVED": {"CLOSED", "REOPENED"},
    "CLOSED": {"REOPENED"},
    "REOPENED": {"ASSIGNED", "IN_PROGRESS", "PENDING_REVIEW", "ESCALATED"},
}

ALLOWED_CONCLUSION_CATEGORIES = {
    "suspicious_activity_identified",
    "insufficient_evidence",
    "false_positive",
    "no_suspicious_activity_established",
    "further_investigation_required",
}

OFFICIAL_INDIA_REPORTING_GUIDANCE: dict[str, object] = {
    "national_helpline": "1930",
    "portal_url": "https://cybercrime.gov.in/",
    "bank_action": "Contact your bank immediately through its verified official customer care channel.",
    "safety_notice": (
        "ARTHA cannot independently freeze accounts, block cards, or reverse transactions. "
        "ARTHA will never ask for your bank password, UPI PIN, card CVV, or OTP."
    ),
}


def is_valid_case_transition(from_status: str, to_status: str) -> bool:
    return to_status in CASE_ALLOWED_TRANSITIONS.get(from_status, set())
