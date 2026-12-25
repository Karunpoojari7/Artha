"""Adversarial URL tests and labelled synthetic URL evaluation corpus for Stage 03."""

from __future__ import annotations

from app.modules.artha_scam_detection.ml_classifier import score_url_ml
from app.modules.artha_scam_detection.risk_aggregator import (
    EvidenceItem,
    aggregate_risk,
)
from app.modules.artha_scam_detection.threat_intel_adapter import check_url_threat_intel
from app.modules.artha_scam_detection.url_lexical import (
    URL_RULE_VERSION,
    analyze_url_lexical,
)
from app.modules.artha_scam_detection.url_normalizer import normalize_url

# Labelled synthetic URL corpus (12 legitimate, 12 malicious).
SYNTHETIC_URL_CORPUS: tuple[tuple[str, int], ...] = (
    # Legitimate (0)
    ("https://www.sbi.co.in/web/personal-banking", 0),
    ("https://retail.onlinesbi.sbi/retail/login.htm", 0),
    ("https://www.hdfcbank.com/personal/pay/cards/credit-cards/millennia-credit-card", 0),
    ("https://www.hdfcbank.com/personal/resources/learning-centre/kyc-verify-guide", 0),
    ("https://www.icicibank.com/personal-banking/insta-banking/internet-banking", 0),
    ("https://www.npci.org.in/what-we-do/upi/product-overview", 0),
    ("https://www.incometax.gov.in/iec/foportal/", 0),
    ("https://www.rbi.org.in/Scripts/NotificationUser.aspx?Id=12345&Mode=0", 0),
    ("https://docs.python.org/3/library/urllib.parse.html?highlight=urlsplit#urllib.parse.urlsplit", 0),
    ("https://github.com/fastapi/fastapi/blob/master/docs/en/docs/tutorial/security/oauth2-jwt.md", 0),
    ("https://www.axisbank.com/retail/cards/credit-card", 0),
    ("https://www.uidai.gov.in/en/my-aadhaar/get-aadhaar.html", 0),
    # Malicious / Phishing (1)
    ("https://sbi-kyc-update.example/login", 1),
    ("https://sbi.co.in.verify-login.example/kyc", 1),
    ("https://\u0430sbi-login.example/kyc", 1),
    ("https://hdfc-pan-verify.example/unlock", 1),
    ("https://sbi.co.in@evil-collect.example/login", 1),
    ("https://evil.example/a%2520b%40sbi.co.in/verify", 1),
    ("https://npci-refund-claim.example/upi", 1),
    ("http://198.51.100.42:8080/sbi/update.apk", 1),
    ("https://bit.ly/urgent-kyc-block", 1),
    ("https://paytm-cashback-claim.xyz/verify?otp=1", 1),
    ("https://electricity-bill-cut.top/pay", 1),
    ("https://icici-reward-points.click/redeem", 1),
)


def _evaluate_url(url: str) -> tuple[int, str, list[str]]:
    norm = normalize_url(url)
    lex = analyze_url_lexical(norm)
    intel = check_url_threat_intel(
        ascii_host=norm.ascii_host,
        url_fingerprint=norm.url_fingerprint,
        include_threat_intel=True,
    )
    ml = score_url_ml(f"{norm.ascii_host}{norm.path}")
    evidence = [
        EvidenceItem(
            code=s.code,
            category="url_lexical",
            severity=s.severity,
            title=s.title,
            evidence=s.evidence,
            weight=s.weight,
            rule_version=s.rule_version,
        )
        for s in lex.signals
    ]
    for r in intel.matched_reasons:
        evidence.append(
            EvidenceItem(
                code="THREAT_INTEL_MATCH",
                category="threat_intel",
                severity="critical",
                title="Threat intel match",
                evidence=r,
                weight=45,
            )
        )
    agg = aggregate_risk(
        evidence_items=evidence,
        ml_probability=ml.probability,
        threat_intel_matches=intel.matches,
        threat_intel_status=intel.status,
        scam_category="credential_phishing" if evidence else "unclassified",
        input_length=len(norm.ascii_host) + len(norm.path),
    )
    return agg.risk_score, agg.risk_level, [e.code for e in evidence]


def test_adversarial_url_edge_cases():
    # 1. Misleading subdomain separating registrable domain from brand subdomain
    sub_norm = normalize_url("https://sbi.co.in.verify-login.example/kyc")
    assert sub_norm.registrable_domain == "verify-login.example"
    assert sub_norm.subdomain == "sbi.co.in"
    _, level, codes = _evaluate_url("https://sbi.co.in.verify-login.example/kyc")
    assert level in {"high", "critical"}
    assert "BRAND_IMPERSONATION_SUBDOMAIN" in codes

    # 2. Encoded %40 authority & %25 double encoding
    _, _, enc_codes = _evaluate_url("https://evil.example/a%2520b%40sbi.co.in/verify")
    assert "SUSPICIOUS_URL_ENCODING" in enc_codes
    assert "USERINFO_AUTHORITY_CONFUSION" in enc_codes

    # 3. Shortened URL
    _, short_level, short_codes = _evaluate_url("https://bit.ly/urgent-kyc-block")
    assert "URL_SHORTENER_OBFUSCATION" in short_codes
    assert short_level in {"medium", "high", "critical"}

    # 4. Unusual port & IP literal (not critical on IP alone without APK/brand)
    ip_only_norm = normalize_url("https://192.0.2.10:8443/status")
    ip_only_lex = analyze_url_lexical(ip_only_norm)
    ip_codes = {s.code for s in ip_only_lex.signals}
    assert "IP_LITERAL_HOST" in ip_codes
    assert "UNUSUAL_PORT" in ip_codes
    assert all(s.rule_version == URL_RULE_VERSION for s in ip_only_lex.signals)

    # 5. Excessively long URL (>2048) fails normalization safely
    long_bad = "https://example.com/" + ("a" * 2060)
    assert normalize_url(long_bad).raw_valid is False

    # 6. Legitimate long URL & legitimate banking URL with 'kyc'/'login'/'verify' words
    _, leg_long_level, _ = _evaluate_url(
        "https://docs.python.org/3/library/urllib.parse.html?highlight=urlsplit#urllib.parse.urlsplit"
    )
    assert leg_long_level == "low"

    _, leg_bank_level, leg_bank_codes = _evaluate_url(
        "https://www.hdfcbank.com/personal/resources/learning-centre/kyc-verify-guide"
    )
    assert leg_bank_level == "low"
    assert "BRAND_IMPERSONATION_DOMAIN" not in leg_bank_codes
    assert "SENSITIVE_LURE_KEYWORDS" not in leg_bank_codes


def test_synthetic_url_corpus_confusion_matrix():
    tp = fp = tn = fn = 0
    for url, truth in SYNTHETIC_URL_CORPUS:
        _, level, _ = _evaluate_url(url)
        pred_malicious = 1 if level in {"medium", "high", "critical"} else 0
        if truth == 1 and pred_malicious == 1:
            tp += 1
        elif truth == 0 and pred_malicious == 1:
            fp += 1
        elif truth == 0 and pred_malicious == 0:
            tn += 1
        else:
            fn += 1

    precision = tp / max(tp + fp, 1)
    recall = tp / max(tp + fn, 1)
    f1 = (2 * precision * recall) / max(precision + recall, 1e-9)
    print(f"SYNTHETIC_URL_CORPUS: TP={tp} FP={fp} TN={tn} FN={fn} P={precision:.3f} R={recall:.3f} F1={f1:.3f}")
    assert tp == 12
    assert fp == 0
    assert tn == 12
    assert fn == 0
