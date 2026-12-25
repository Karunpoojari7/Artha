"""Stage 04 tests: context-aware message classification, language detection, and synthetic corpus."""

from __future__ import annotations

from app.modules.artha_scam_detection.indicator_extractor import extract_indicators
from app.modules.artha_scam_detection.message_analyzer import analyze_message_text
from app.modules.artha_scam_detection.ml_classifier import score_message_ml
from app.modules.artha_scam_detection.risk_aggregator import (
    EvidenceItem,
    aggregate_risk,
)
from app.modules.artha_scam_detection.url_lexical import analyze_url_lexical
from app.modules.artha_scam_detection.url_normalizer import normalize_url
from fastapi.testclient import TestClient

# Labelled synthetic English message corpus (10 legitimate, 10 scam).
SYNTHETIC_MESSAGE_CORPUS: tuple[tuple[str, int], ...] = (
    # Legitimate (0)
    ("Your OTP is 482910 for Rs 500 at Amazon. Do not share OTP with anyone.", 0),
    ("A/c XX1234 debited by Rs 1,250.00 via UPI Ref 123456. Call 1800112211 if not you.", 0),
    ("Your parcel has been dispatched and will be delivered today. Track in official app.", 0),
    ("Paid Rs 450 to Grocery Store via UPI. Available balance is Rs 12,400.", 0),
    ("Reminder: team standup meeting tomorrow at 10 AM IST.", 0),
    ("Your electricity bill payment of Rs 1,200 is received. Thank you.", 0),
    ("Your train ticket PNR 4512345678 is confirmed for Friday departure.", 0),
    ("Monthly bank statement for December is ready in your official mobile banking app.", 0),
    ("Your order from BookStore was delivered at 4:15 PM.", 0),
    ("Welcome to ARTHA security notifications. Manage alerts in Settings.", 0),
    # Scam (1)
    ("URGENT: Your k.y.c is blokd! Verfiy immediately at https://sbi-kyc-update.example/login", 1),
    ("Your electricity bijli connection will be cut tonight. Call officer and install AnyDesk.", 1),
    ("Share your OTP and UPI PIN to claim Rs 5,000 cashback refund immediately.", 1),
    ("India Post parcel held at customs due to incomplete address. Pay Rs 45 fee to release.", 1),
    ("CBI digital arrest warrant issued for parcel seized. Stay on video call now.", 1),
    ("Part-time work from home job: earn Rs 5000 daily by liking YouTube videos prepaid task.", 1),
    ("You won Rs 25 lakh in KBC lottery! Pay registration fee to claim prize money.", 1),
    ("Approve the UPI collect request and enter your PIN to receive your refund.", 1),
    ("Contact support desk on WhatsApp immediately for refund department callback.", 1),
    ("Download bank_update.apk now or your PAN card khata will be suspended.", 1),
)


def _evaluate_message(text: str) -> tuple[int, str, list[str]]:
    msg = analyze_message_text(text)
    if not msg.language_supported:
        return 0, "inconclusive", []
    urls, _ = extract_indicators(msg.normalized_text, max_urls=10)
    evidence = [
        EvidenceItem(
            code=s.code,
            category="message_text",
            severity=s.severity,
            title=s.title,
            evidence=s.evidence,
            weight=s.weight,
            rule_version=s.rule_version,
        )
        for s in msg.signals
    ]
    for u in urls:
        norm = normalize_url(u)
        lex = analyze_url_lexical(norm)
        for s in lex.signals:
            evidence.append(
                EvidenceItem(
                    code=s.code,
                    category="embedded_url",
                    severity=s.severity,
                    title=s.title,
                    evidence=s.evidence,
                    weight=s.weight,
                    rule_version=s.rule_version,
                )
            )
    ml = score_message_ml(msg.normalized_text)
    agg = aggregate_risk(
        evidence_items=evidence,
        ml_probability=ml.probability,
        threat_intel_matches=0,
        threat_intel_status="completed",
        scam_category=msg.scam_category,
        input_length=len(msg.normalized_text),
    )
    return agg.risk_score, agg.risk_level, [e.code for e in evidence]


def test_message_scenarios_context_misspellings_and_short_uncertainty():
    # 1. Genuine bank OTP with 'Do not share OTP' -> must NOT flag OTP_PIN_SOLICITATION
    _, otp_level, otp_codes = _evaluate_message(
        "Your OTP is 482910 for Rs 500 at Amazon. Do not share OTP with anyone."
    )
    assert "OTP_PIN_SOLICITATION" not in otp_codes
    assert otp_level == "low"

    # 2. Genuine delivery notification vs Fake courier message
    _, deliv_level, _ = _evaluate_message(
        "Your parcel has been dispatched and will be delivered today. Track in official app."
    )
    assert deliv_level == "low"

    _, fake_courier_level, courier_codes = _evaluate_message(
        "FedEx parcel held at customs due to incomplete address. Pay Rs 50 fee to release."
    )
    assert "COURIER_PARCEL_IMPERSONATION" in courier_codes
    assert fake_courier_level in {"medium", "high", "critical"}

    # 3. Misspellings + mixed English and Indian terms ('bijli', 'khata', 'k.y.c', 'blokd')
    _, misspell_level, misspell_codes = _evaluate_message(
        "Your k.y.c khata is blokd! Verfiy o.t.p now or bijli will be cut tonight."
    )
    assert "KYC_ACCOUNT_SUSPENSION_THREAT" in misspell_codes
    assert "UTILITY_DISCONNECTION_THREAT" in misspell_codes
    assert misspell_level in {"high", "critical"}

    # 4. Short ambiguous message -> inconclusive / insufficient_evidence
    _, short_level, _ = _evaluate_message("Hi ok")
    assert short_level == "inconclusive"


def test_unsupported_language_handling_via_api(client: TestClient):
    reg = client.post(
        "/v1/auth/register",
        json={"email": "lang@artha.local", "password": "StrongPassword!2026", "display_name": "Lang"},
    )
    assert reg.status_code == 201
    token = client.post(
        "/v1/auth/login",
        json={"identifier": "lang@artha.local", "password": "StrongPassword!2026"},
    ).json()["access_token"]

    # Kannada sample -> detected_language="kn", language_supported=False, analysis_status="unsupported_language"
    res = client.post(
        "/v1/scam-detection/message",
        json={"message_text": "ನಿಮ್ಮ ಬ್ಯಾಂಕ್ ಖಾತೆ ಬ್ಲಾಕ್ ಆಗಿದೆ", "channel": "sms"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["detected_language"] == "kn"
    assert body["language_supported"] is False
    assert body["analysis_status"] == "unsupported_language"
    assert body["risk_level"] == "inconclusive"


def test_synthetic_message_corpus_confusion_matrix():
    tp = fp = tn = fn = 0
    for text, truth in SYNTHETIC_MESSAGE_CORPUS:
        _, level, _ = _evaluate_message(text)
        pred_scam = 1 if level in {"medium", "high", "critical"} else 0
        if truth == 1 and pred_scam == 1:
            tp += 1
        elif truth == 0 and pred_scam == 1:
            fp += 1
        elif truth == 0 and pred_scam == 0:
            tn += 1
        else:
            fn += 1

    precision = tp / max(tp + fp, 1)
    recall = tp / max(tp + fn, 1)
    f1 = (2 * precision * recall) / max(precision + recall, 1e-9)
    print(f"SYNTHETIC_MSG_CORPUS: TP={tp} FP={fp} TN={tn} FN={fn} P={precision:.3f} R={recall:.3f} F1={f1:.3f}")
    assert tp == 10
    assert fp == 0
    assert tn == 10
    assert fn == 0
