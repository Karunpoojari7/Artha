"""Message text normalisation, language detection, PII redaction, and context-aware scam rules."""

from __future__ import annotations

import re
from dataclasses import dataclass

MESSAGE_RULE_VERSION = "m1-msg-rules-2026.12"

_ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\ufeff]")
_MULTI_SPACE_RE = re.compile(r"\s+")

# Sensitive PII / credential patterns redacted before persistence or logging
_OTP_PIN_RE = re.compile(r"(?i)\b(otp|pin|mpin|cvv|passcode)\s*(?:is|:|=|\-)?\s*(\d{4,8})\b")
_PAN_RE = re.compile(r"\b([A-Z]{5}[0-9]{4}[A-Z])\b")
_AADHAAR_RE = re.compile(r"\b(\d{4}[\s\-]?\d{4}[\s\-]?\d{4})\b")
_ACCOUNT_NUM_RE = re.compile(r"\b(\d{5,14})(\d{4})\b")

# Genuine defensive bank/OTP phrasing: "Do not share OTP with anyone"
_DEFENSIVE_OTP_PHRASE_RE = re.compile(
    r"(?i)\b(do\s+not|never|don't)\s+share\s+(your\s+)?(this\s+)?(otp|pin|mpin|cvv|password)\b"
)


@dataclass(frozen=True)
class MessageSignal:
    code: str
    severity: str
    title: str
    evidence: str
    weight: int
    rule_version: str = MESSAGE_RULE_VERSION


@dataclass(frozen=True)
class MessageAnalysisResult:
    normalized_text: str
    redacted_preview: str
    detected_language: str  # en | hi | kn | other | unknown
    language_supported: bool
    signals: tuple[MessageSignal, ...]
    scam_category: str


def detect_message_language(text: str) -> tuple[str, bool]:
    """Detect primary script/language; only English ('en') is supported in Stage 04."""
    latin = 0
    devanagari = 0
    kannada = 0
    other_alpha = 0
    for ch in text:
        if not ch.isalpha():
            continue
        cp = ord(ch)
        if 0x0900 <= cp <= 0x097F:
            devanagari += 1
        elif 0x0C80 <= cp <= 0x0CFF:
            kannada += 1
        elif ("A" <= ch <= "Z") or ("a" <= ch <= "z"):
            latin += 1
        else:
            other_alpha += 1

    total = latin + devanagari + kannada + other_alpha
    if total == 0:
        return "unknown", True
    if latin >= 5 and (devanagari >= 3 or kannada >= 3):
        return "mixed", False
    if kannada > latin and kannada >= devanagari:
        return "kn", False
    if devanagari > latin and devanagari >= kannada:
        return "hi", False
    if other_alpha > latin:
        return "other", False
    return "en", True


_RULES: tuple[tuple[str, str, str, re.Pattern[str], int, str], ...] = (
    (
        "OTP_PIN_SOLICITATION",
        "critical",
        "Requests OTP, UPI PIN, MPIN, or CVV",
        re.compile(
            r"(?i)\b(share|send|enter|tell|forward|provid[a-z]*|verf?iy|verify)\b.{0,35}"
            r"\b(o\.?t\.?p|otp|upi\s*pin|mpin|cvv|password)\b"
        ),
        42,
        "credential_theft",
    ),
    (
        "REMOTE_ACCESS_APP_LURE",
        "critical",
        "Remote screen-sharing or unknown APK installation requested",
        re.compile(r"(?i)\b(anydesk|teamviewer|quicksupport|rustdesk|screen\s*share|install\s+apk)\b"),
        40,
        "remote_access_scam",
    ),
    (
        "KYC_ACCOUNT_SUSPENSION_THREAT",
        "high",
        "Urgent KYC/PAN/account suspension threat",
        re.compile(
            r"(?i)\b(k\.?y\.?c|kyc|pan\s*card|aadhaar|khata|account)\b.{0,40}\b"
            r"(suspend|suspnd|block|blokd|deactivat|expir|freez|hold|clos)[a-z]*\b"
        ),
        30,
        "kyc_phishing",
    ),
    (
        "UTILITY_DISCONNECTION_THREAT",
        "high",
        "Electricity, gas, or challan disconnection coercion",
        re.compile(
            r"(?i)\b(electricity|bijli|power|gas|fastag|challan|bill)\b.{0,40}\b"
            r"(disconnect|cut|unpaid|tonight|today|officer)\b"
        ),
        28,
        "utility_scam",
    ),
    (
        "COURIER_PARCEL_IMPERSONATION",
        "high",
        "Courier or parcel customs/address-update lure",
        re.compile(
            r"(?i)\b(parcel|courier|package|fedex|dhl|india\s*post|consignment)\b.{0,45}\b"
            r"(customs|seized|held|incomplete\s+address|re-?delivery|duty|fee|update\s+address)\b"
        ),
        30,
        "courier_impersonation",
    ),
    (
        "DIGITAL_ARREST_COERCION",
        "critical",
        "Law-enforcement or customs 'digital arrest' intimidation",
        re.compile(
            r"(?i)\b(digital\s*arrest|cbi|ncb|ed\b|customs|trai|warrant|money\s*laundering|parcel\s*seized)\b"
        ),
        36,
        "impersonation_extortion",
    ),
    (
        "FAKE_CUSTOMER_CARE_CALLBACK",
        "high",
        "Unverified customer-care callback lure",
        re.compile(
            r"(?i)\b(customer\s*care|helpline|support\s*desk|refund\s*department)\b.{0,40}\b"
            r"(call\s+back|whatsapp|contact\s+immediately|helpline\s+number)\b"
        ),
        26,
        "fake_customer_care",
    ),
    (
        "INVESTMENT_OR_JOB_TASK_SCAM",
        "high",
        "Guaranteed trading profit or prepaid WFH/task scam language",
        re.compile(
            r"(?i)\b(guaranteed\s*return|double\s*your\s*money|vip\s*trading|part[-\s]*time\s*job|"
            r"work\s*from\s*home.{0,20}(daily|earn)|like\s*youtube|prepaid\s*task)\b"
        ),
        28,
        "investment_task_scam",
    ),
    (
        "LOTTERY_PRIZE_SCAM",
        "high",
        "Lottery, KBC, or prize fee solicitation",
        re.compile(
            r"(?i)\b(won\s+(rs|inr|₹|\d+\s*(lakh|crore))|lottery|lucky\s*draw|kbc\s*winner|prize\s*money)\b"
            r".{0,45}\b(claim|fee|tax|processing|register)\b"
        ),
        30,
        "lottery_prize_scam",
    ),
    (
        "UPI_COLLECT_LURE",
        "high",
        "Claims you must accept a UPI collect/PIN prompt to receive money",
        re.compile(
            r"(?i)\b(enter\s*(your\s*)?pin|approve\s*(the\s*)?(collect|request)|scan\s*qr)\b"
            r".{0,35}\b(receive|claim|refund|cashback|credit)\b"
        ),
        34,
        "upi_collect_fraud",
    ),
    (
        "SUSPICIOUS_PAYMENT_INSTRUCTION",
        "high",
        "Requests upfront fee or urgent transfer via UPI/QR",
        re.compile(
            r"(?i)\b(pay|transfer|send)\s+(rs\.?|inr|₹)?\s*\d+.{0,35}\b"
            r"(processing\s*fee|registration\s*fee|customs\s*duty|unlock|release)\b"
        ),
        28,
        "suspicious_payment_instruction",
    ),
    (
        "URGENCY_PRESSURE",
        "medium",
        "Artificial urgency or immediate-action pressure",
        re.compile(r"(?i)\b(within\s*\d+\s*(min|minute|hour)|immediately|urgent|act\s*now|last\s*warning)\b"),
        14,
        "social_engineering",
    ),
)


def redact_sensitive_message_text(text: str) -> str:
    """Mask OTPs, PINs, PAN, Aadhaar, and long numeric account/card sequences."""
    masked = _OTP_PIN_RE.sub(r"\1:[REDACTED]", text)
    masked = _PAN_RE.sub("[PAN_REDACTED]", masked)
    masked = _AADHAAR_RE.sub("[AADHAAR_REDACTED]", masked)
    masked = _ACCOUNT_NUM_RE.sub(r"****\2", masked)
    return masked


def analyze_message_text(raw_text: str) -> MessageAnalysisResult:
    """Normalise untrusted message text, detect language, redact PII, and extract scam signals."""
    cleaned = _ZERO_WIDTH_RE.sub("", raw_text)
    normalized = _MULTI_SPACE_RE.sub(" ", cleaned).strip()
    detected_language, language_supported = detect_message_language(normalized)
    redacted_full = redact_sensitive_message_text(normalized)
    preview = redacted_full[:240]

    if not language_supported:
        return MessageAnalysisResult(
            normalized_text=normalized,
            redacted_preview=preview,
            detected_language=detected_language,
            language_supported=False,
            signals=(),
            scam_category="unsupported_language",
        )

    is_defensive_bank_otp = bool(_DEFENSIVE_OTP_PHRASE_RE.search(normalized))
    signals: list[MessageSignal] = []
    top_category = "unclassified"
    top_weight = 0

    for code, severity, title, pattern, weight, category in _RULES:
        if code == "OTP_PIN_SOLICITATION" and is_defensive_bank_otp:
            continue
        match = pattern.search(normalized)
        if match:
            snippet = redact_sensitive_message_text(match.group(0))[:120]
            signals.append(
                MessageSignal(
                    code=code,
                    severity=severity,
                    title=title,
                    evidence=f"Matched phrase: '{snippet}'",
                    weight=weight,
                )
            )
            if weight > top_weight:
                top_weight = weight
                top_category = category

    return MessageAnalysisResult(
        normalized_text=normalized,
        redacted_preview=preview,
        detected_language=detected_language,
        language_supported=True,
        signals=tuple(signals),
        scam_category=top_category,
    )
