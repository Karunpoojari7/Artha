# Model 1 — URL Detection Synthetic Test Report

**Test Suite:** `tests/test_scam_detection_url.py`, `tests/test_scam_detection_url_corpus.py`  
**Ruleset Version:** `m1-url-rules-2026.12`  
**ML Baseline Version:** `m1-url-tfidf-v1`  

---

## 1. Adversarial Edge-Case Coverage (Verified)
- Homograph mixed-script domain (`https://аsbi-login.example/kyc`) → flagged `IDN_HOMOGLYPH_RISK`.
- Encoded `%40` authority + `%25` double-encoding → flagged `USERINFO_AUTHORITY_CONFUSION` and `SUSPICIOUS_URL_ENCODING`.
- Misleading subdomain (`https://sbi.co.in.verify-login.example/kyc`) → `registrable_domain = "verify-login.example"`, `subdomain = "sbi.co.in"`, flagged `BRAND_IMPERSONATION_SUBDOMAIN`.
- URL shortener (`https://bit.ly/urgent-kyc-block`) → flagged `URL_SHORTENER_OBFUSCATION`.
- Non-standard port + IP literal (`https://192.0.2.10:8443/status`) → flagged `IP_LITERAL_HOST` + `UNUSUAL_PORT` (moderate context check, not automatic critical).
- Excessively long input (`> 2048` chars) & NUL control characters → safely marked `raw_valid=False`.
- Legitimate long URL & legitimate banking URL containing `kyc`/`verify` (`https://www.hdfcbank.com/personal/resources/learning-centre/kyc-verify-guide`) → scored `low` with zero false-positive brand/lure alerts.

---

## 2. Labelled Synthetic URL Corpus Results
- **Corpus Size:** 24 synthetic URLs (12 legitimate, 12 malicious/phishing).
- **Observed Confusion Matrix (decision threshold `risk_level in {"medium", "high", "critical"}`):**
  - **TP:** `12`
  - **FP:** `0`
  - **TN:** `12`
  - **FN:** `0`
  - **Precision:** `1.000`
  - **Recall:** `1.000`
  - **F1:** `1.000`

> **Important Limitation:** These metrics are measured on a small, controlled synthetic corpus (`SYNTHETIC_URL_CORPUS`) and **do not represent real-world phishing detection performance**. Independent real-world/holdout evaluation is required before claiming production detection accuracy.
