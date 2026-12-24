"""Reusable security utilities: PII redaction at boundaries and constant-time crypto helpers."""

from __future__ import annotations

import hashlib
import hmac
import re
from typing import Any

_SENSITIVE_KEYS = frozenset(
    {
        "password",
        "password_hash",
        "secret",
        "token",
        "access_token",
        "refresh_token",
        "otp",
        "code",
        "totp_secret",
        "manual_entry_key",
        "recovery_code",
        "pan",
        "aadhaar",
        "account_number",
        "iban",
        "ifsc",
        "upi_id",
        "phone",
        "email",
    }
)

_PAN_RE = re.compile(r"\b([A-Z]{5}[0-9]{4}[A-Z])\b")
_AADHAAR_RE = re.compile(r"\b(\d{4}\s?\d{4}\s?\d{4})\b")


def mask_identifier(value: str) -> str:
    """Mask an identifier while keeping minimal debugging suffix."""
    cleaned = value.strip()
    if len(cleaned) <= 4:
        return "***"
    return f"***{cleaned[-4:]}"


def redact_pii_text(text: str) -> str:
    """Redact common Indian PII patterns (PAN, Aadhaar) in free-text fields."""
    masked = _PAN_RE.sub("[REDACTED_PAN]", text)
    masked = _AADHAAR_RE.sub("[REDACTED_AADHAAR]", masked)
    return masked


def redact_pii_dict(payload: dict[str, Any]) -> dict[str, Any]:
    """Recursively redact sensitive keys and PII patterns before event/log emission."""
    sanitized: dict[str, Any] = {}
    for key, val in payload.items():
        lowered = key.lower()
        if any(tok in lowered for tok in _SENSITIVE_KEYS):
            sanitized[key] = mask_identifier(val) if isinstance(val, str) else "[REDACTED]"
        elif isinstance(val, dict):
            sanitized[key] = redact_pii_dict(val)
        elif isinstance(val, list):
            sanitized[key] = [
                redact_pii_dict(item)
                if isinstance(item, dict)
                else (redact_pii_text(item) if isinstance(item, str) else item)
                for item in val
            ]
        elif isinstance(val, str):
            sanitized[key] = redact_pii_text(val)
        else:
            sanitized[key] = val
    return sanitized


def constant_time_equals(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def hmac_sha256_hex(*, key: bytes, message: str) -> str:
    return hmac.new(key, message.encode("utf-8"), hashlib.sha256).hexdigest()
