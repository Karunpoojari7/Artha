"""Tests for configuration validation and PII/secret log redaction."""

import json
import logging

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.core.logging import RedactingJsonFormatter, correlation_id_ctx, redact_sensitive_text


def test_production_rejects_default_jwt_secret() -> None:
    with pytest.raises(ValidationError):
        Settings(env="production", jwt_secret_key="CHANGE_ME_LOCAL_DEV_ONLY_MIN_32_CHARS")


def test_production_rejects_default_otp_hmac_secret() -> None:
    with pytest.raises(ValidationError):
        Settings(
            env="production",
            jwt_secret_key="a_very_strong_and_unique_production_secret_key_32_plus",
            otp_hmac_secret="CHANGE_ME_LOCAL_DEV_OTP_HMAC_SECRET_32",
            totp_encryption_key="a_very_strong_and_unique_production_totp_aes_key_32_plus",
        )


def test_production_rejects_shared_or_default_totp_encryption_key() -> None:
    jwt_secret = "a_very_strong_and_unique_production_secret_key_32_plus"
    otp_secret = "a_very_strong_and_unique_production_otp_hmac_key_32_plus"
    with pytest.raises(ValidationError):
        Settings(
            env="production",
            jwt_secret_key=jwt_secret,
            otp_hmac_secret=otp_secret,
        )
    with pytest.raises(ValidationError):
        Settings(
            env="production",
            jwt_secret_key=jwt_secret,
            otp_hmac_secret=otp_secret,
            totp_encryption_key=jwt_secret,
        )


def test_production_accepts_strong_jwt_secret() -> None:
    cfg = Settings(
        env="production",
        jwt_secret_key="a_very_strong_and_unique_production_secret_key_32_plus",
        otp_hmac_secret="a_very_strong_and_unique_production_otp_hmac_key_32_plus",
        totp_encryption_key="a_very_strong_and_unique_production_totp_aes_key_32_plus",
    )
    assert cfg.env == "production"


def test_sensitive_text_redaction() -> None:
    raw = (
        "Attempt login password=SuperSecret123 otp=482910 pin=1234 cvv=999 "
        "Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.abc.def account=12345678901234"
    )
    redacted = redact_sensitive_text(raw)
    assert "SuperSecret123" not in redacted
    assert "482910" not in redacted
    assert "1234" not in redacted or "****1234" in redacted
    assert "999" not in redacted
    assert "eyJhbGciOiJIUzI1NiJ9" not in redacted
    assert "12345678901234" not in redacted
    assert "****1234" in redacted


def test_json_log_formatter_includes_correlation_id_and_redacts() -> None:
    formatter = RedactingJsonFormatter()
    token = correlation_id_ctx.set("corr_log_999")
    try:
        record = logging.LogRecord(
            name="artha.test",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="User supplied otp=654321",
            args=(),
            exc_info=None,
        )
        formatted = formatter.format(record)
        parsed = json.loads(formatted)
        assert parsed["correlation_id"] == "corr_log_999"
        assert "654321" not in parsed["message"]
        assert "[REDACTED]" in parsed["message"]
    finally:
        correlation_id_ctx.reset(token)
