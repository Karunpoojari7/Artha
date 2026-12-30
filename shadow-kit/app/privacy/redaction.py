"""PII and secret redaction helpers for logs and error messages."""

from __future__ import annotations

import re

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"\b(?:\+91|0)?[6-9]\d{9}\b")
_LONG_DIGITS_RE = re.compile(r"\b\d{9,18}\b")


def redact_text(value: str) -> str:
    text = _EMAIL_RE.sub("[REDACTED_EMAIL]", value)
    text = _PHONE_RE.sub("[REDACTED_PHONE]", text)
    text = _LONG_DIGITS_RE.sub("[REDACTED_NUM]", text)
    return text
