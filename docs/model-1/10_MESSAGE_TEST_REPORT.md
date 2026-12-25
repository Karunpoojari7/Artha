# Model 1 — Message Detection Synthetic Test Report

**Test Suite:** `tests/test_scam_detection_message.py`, `tests/test_scam_detection_message_corpus.py`  
**Ruleset Version:** `m1-msg-rules-2026.12`  
**ML Baseline Version:** `m1-msg-tfidf-v1`  

---

## 1. Scenario Verification
- **Genuine bank OTP notification (`"Do not share OTP with anyone"`):** Scored `low` (`OTP_PIN_SOLICITATION` suppressed by defensive-phrase context).
- **Genuine delivery vs. fake courier customs message:** Genuine delivery scored `low`; fake FedEx customs fee message flagged `COURIER_PARCEL_IMPERSONATION`.
- **Misspellings & mixed English/Indian terms (`k.y.c`, `blokd`, `verfiy`, `khata`, `bijli`):** Flagged `KYC_ACCOUNT_SUSPENSION_THREAT` and `UTILITY_DISCONNECTION_THREAT`.
- **Short ambiguous message (`"Hi ok"`):** Returned `risk_level="indeterminate"`.
- **Unsupported non-English script (Kannada sample via API):** Returned `detected_language="kn"`, `language_supported=false`, `analysis_status="unsupported_language"`, `risk_level="indeterminate"`.
- **PII/OTP redaction:** Raw OTPs, PAN, Aadhaar, and account numbers masked in `redacted_preview` and excluded from logs.

---

## 2. Labelled Synthetic English Message Corpus Results
- **Corpus Size:** 20 synthetic English messages (10 legitimate, 10 scam).
- **Observed Confusion Matrix (decision threshold `risk_level in {"medium", "high", "critical"}`):**
  - **TP:** `10`
  - **FP:** `0`
  - **TN:** `10`
  - **FN:** `0`
  - **Precision:** `1.000`
  - **Recall:** `1.000`
  - **F1:** `1.000`

> **Important Limitation:** These metrics are measured on a small synthetic English corpus (`SYNTHETIC_MESSAGE_CORPUS`) and **do not represent real-world scam detection performance**. Multilingual (Kannada/Hindi) detection is explicitly disabled/marked unsupported until independently evaluated.
