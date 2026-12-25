"""Unit tests for Model 1 URL normalization and lexical analysis."""

from __future__ import annotations

from app.modules.artha_scam_detection.url_lexical import analyze_url_lexical
from app.modules.artha_scam_detection.url_normalizer import normalize_url


def test_normalize_url_handles_idn_and_mixed_script_homoglyph():
    # Cyrillic 'а' (U+0430) mixed with Latin 'sbi'
    homoglyph_url = "https://\u0430sbi-login.example/kyc"
    norm = normalize_url(homoglyph_url)
    assert norm.raw_valid is True
    assert norm.is_idn is True
    assert norm.has_mixed_script is True
    assert norm.ascii_host.startswith("xn--")

    lex = analyze_url_lexical(norm)
    codes = {s.code for s in lex.signals}
    assert "IDN_HOMOGLYPH_RISK" in codes
    assert "SENSITIVE_LURE_KEYWORDS" in codes


def test_normalize_url_rejects_control_chars_and_flags_userinfo_and_ip():
    ctrl = normalize_url("https://example.com/\x00evil")
    assert ctrl.raw_valid is False
    assert "MALFORMED_OR_CONTROL_CHARS" in ctrl.parse_warnings

    userinfo = normalize_url("https://sbi.co.in@198.51.100.42/verify.apk")
    lex = analyze_url_lexical(userinfo)
    codes = {s.code for s in lex.signals}
    assert "USERINFO_AUTHORITY_CONFUSION" in codes
    assert "IP_LITERAL_HOST" in codes
    assert "APK_DOWNLOAD_LINK" in codes


def test_official_domain_does_not_trigger_brand_impersonation():
    norm = normalize_url("https://www.sbi.co.in/web/personal-banking")
    lex = analyze_url_lexical(norm)
    codes = {s.code for s in lex.signals}
    assert "BRAND_IMPERSONATION_DOMAIN" not in codes
    assert "INSECURE_HTTP_SCHEME" not in codes
