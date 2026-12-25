"""Unit tests for Model 1 message analysis, PII redaction, and bounded indicator extraction."""

from __future__ import annotations

from app.modules.artha_scam_detection.indicator_extractor import extract_indicators
from app.modules.artha_scam_detection.message_analyzer import (
    analyze_message_text,
    redact_sensitive_message_text,
)


def test_message_redacts_otp_pan_aadhaar_and_account_numbers():
    raw = (
        "Your OTP: 482910 for PAN ABCDE1234F and Aadhaar 1234-5678-9012 "
        "on account 123456789012. Share OTP now."
    )
    redacted = redact_sensitive_message_text(raw)
    assert "482910" not in redacted
    assert "ABCDE1234F" not in redacted
    assert "1234-5678-9012" not in redacted
    assert "123456789012" not in redacted
    assert "[REDACTED]" in redacted
    assert "[PAN_REDACTED]" in redacted
    assert "[AADHAAR_REDACTED]" in redacted

    res = analyze_message_text(raw)
    assert res.scam_category == "credential_theft"
    assert any(s.code == "OTP_PIN_SOLICITATION" for s in res.signals)


def test_message_detects_kyc_remote_access_and_digital_arrest():
    kyc = analyze_message_text(
        "URGENT: Your KYC is expired and account will be blocked tonight. Install AnyDesk."
    )
    codes = {s.code for s in kyc.signals}
    assert "KYC_ACCOUNT_SUSPENSION_THREAT" in codes
    assert "REMOTE_ACCESS_APP_LURE" in codes
    assert "URGENCY_PRESSURE" in codes

    arrest = analyze_message_text(
        "CBI customs warrant issued for digital arrest due to parcel seized."
    )
    assert arrest.scam_category == "impersonation_extortion"
    assert any(s.code == "DIGITAL_ARREST_COERCION" for s in arrest.signals)


def test_indicator_extractor_caps_urls_and_masks_upi_and_phone():
    many_urls = " ".join(f"https://example{i}.com/path" for i in range(15))
    text = f"{many_urls} Pay to fraudster@okicici or call +91 9876543210 for update.apk"
    urls, obs = extract_indicators(text, max_urls=10)
    assert len(urls) == 10
    types = {o.indicator_type: o.masked_value for o in obs}
    assert types["upi_vpa"] == "fr***@okicici"
    assert types["phone"] == "******3210"
    assert types["apk_file"] == "update.apk"
