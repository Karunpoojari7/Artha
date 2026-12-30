"""Structured logging configuration with PII and secret redaction."""

from __future__ import annotations

import logging
import re

_REDACT_PATTERNS = [
    re.compile(r"(SHADOW_HASH_SECRET|SHADOW_ADMIN_TOKEN|Bearer\s+[A-Za-z0-9._\-]+)", re.IGNORECASE),
    re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    re.compile(r"\b(?:\+91|0)?[6-9]\d{9}\b"),
]


class PiiRedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            msg = record.msg
            for pat in _REDACT_PATTERNS:
                msg = pat.sub("[REDACTED]", msg)
            record.msg = msg
        return True


def configure_shadow_logging(level: int = logging.INFO) -> logging.Logger:
    logger = logging.getLogger("artha.shadow_kit")
    logger.setLevel(level)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s")
        )
        handler.addFilter(PiiRedactingFilter())
        logger.addHandler(handler)
    return logger
