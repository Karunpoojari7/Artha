"""Structured JSON logging with correlation ID propagation and PII/secret redaction."""

import json
import logging
import re
import uuid
from contextvars import ContextVar
from datetime import UTC, datetime

correlation_id_ctx: ContextVar[str] = ContextVar("correlation_id", default="")

# Patterns that must never appear unredacted in application logs (SRS / Security Requirements).
_SENSITIVE_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"(?i)(bearer\s+)[A-Za-z0-9\-._~+/]+=*"), r"\1[REDACTED]"),
    (
        re.compile(
            r"(?i)(password|passwd|otp|pin|cvv|secret|token|api_key|authorization)"
            r"(\s*[:=]\s*[\"']?)([^\"'\s,;]+)"
        ),
        r"\1\2[REDACTED]",
    ),
    # Mask long numeric account-like sequences (9 to 18 digits) preserving last 4 digits.
    (re.compile(r"\b(\d{5,14})(\d{4})\b"), r"****\2"),
]


def redact_sensitive_text(text: str) -> str:
    """Redact credentials, OTPs, PINs, CVVs, tokens, and full account numbers."""
    redacted = text
    for pattern, replacement in _SENSITIVE_PATTERNS:
        redacted = pattern.sub(replacement, redacted)
    return redacted


def generate_correlation_id() -> str:
    """Generate a request correlation identifier."""
    return f"corr_{uuid.uuid4().hex[:16]}"


class RedactingJsonFormatter(logging.Formatter):
    """Formats log records as single-line JSON with sensitive data redacted."""

    def format(self, record: logging.LogRecord) -> str:
        message = redact_sensitive_text(record.getMessage())
        payload: dict[str, object] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": message,
            "correlation_id": getattr(record, "correlation_id", None)
            or correlation_id_ctx.get()
            or None,
        }
        if record.exc_info:
            payload["exception"] = redact_sensitive_text(self.formatException(record.exc_info))
        return json.dumps(payload, ensure_ascii=False)


class RedactingPlainFormatter(logging.Formatter):
    """Human-readable formatter with redaction for local console debugging."""

    def format(self, record: logging.LogRecord) -> str:
        corr = correlation_id_ctx.get() or "-"
        msg = redact_sensitive_text(record.getMessage())
        return f"{record.levelname} [{corr}] {record.name}: {msg}"


def configure_logging(level: str = "INFO", use_json: bool = True) -> None:
    """Configure root and uvicorn loggers with redaction."""
    root_logger = logging.getLogger()
    root_logger.setLevel(level.upper())
    root_logger.handlers.clear()

    handler = logging.StreamHandler()
    handler.setFormatter(RedactingJsonFormatter() if use_json else RedactingPlainFormatter())
    root_logger.addHandler(handler)

    for logger_name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        uv_logger = logging.getLogger(logger_name)
        uv_logger.handlers.clear()
        uv_logger.propagate = True
