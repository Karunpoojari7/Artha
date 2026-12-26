# ARTHA Model 1 — URL Detection Evaluation

**Date:** 2026-12-26  
**Evaluator:** `app.modules.artha_scam_detection.ml.train_and_eval` (`RANDOM_SEED=42`, `scikit-learn 1.9.1`, `numpy 2.4.6`)  
**Hold-Out Split:** `12` deduplicated synthetic URLs (`6` benign, `6` malicious; `28` train)

---

## 1. ML Baseline Metrics (Synthetic Hold-Out Split)

| Model | Accuracy | Precision | Recall | F1 | MCC | PR-AUC | Brier Score | FPR | FNR | Mean Latency (ms) | Confusion Matrix |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `url_logreg` | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 0.1626 | 0.0000 | 0.0000 | 0.0980 | TN=6, FP=0, FN=0, TP=6 |
| `url_rf` | 0.8333 | 0.7500 | 1.0000 | 0.8571 | 0.7071 | 1.0000 | 0.1620 | 0.3333 | 0.0000 | 0.3757 | TN=4, FP=2, FN=0, TP=6 |

> **Honest Scope Note:** These metrics were measured on a `12`-URL synthetic hold-out split and establish pipeline reproducibility only—not real-world phishing accuracy.

## 2. Deterministic URL Rules Implemented (`url_lexical.py`)
- `USERINFO_AUTHORITY_CONFUSION`, `BACKSLASH_AUTHORITY_CONFUSION`, `SUSPICIOUS_URL_ENCODING`, `IP_LITERAL_HOST`, `UNUSUAL_PORT`, `UNUSUAL_SCHEME`, `INSECURE_HTTP_SCHEME`, `IDN_HOMOGLYPH_RISK`, `PUNYCODE_IDN_DOMAIN`, `URL_SHORTENER_OBFUSCATION`, `HIGH_ABUSE_TLD` (`SUSPICIOUS_TLD`), `EXCESSIVE_SUBDOMAINS`, `BRAND_IMPERSONATION_DOMAIN` / `BRAND_IMPERSONATION_SUBDOMAIN`, `SENSITIVE_LURE_KEYWORDS`, `CREDENTIAL_QUERY_PARAMETERS`, `REDIRECT_PARAM_MANIPULATION`, `APK_DOWNLOAD_LINK`, `MALFORMED_URL`.
- Unknown domains are **never** classified as malicious automatically (`https://www.example-bakery.com/menu` → `NO_KNOWN_THREATS_DETECTED`, score `12`).
- Submitted URLs are **never** fetched from the backend.
