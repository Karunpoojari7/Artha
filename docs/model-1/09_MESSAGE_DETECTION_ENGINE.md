# Model 1 — Message Scam Detection Engine (`artha_scam_detection`)

## 1. Supported Language & Multilingual Roadmap
- **Initial Supported Language:** English (`en`), including mixed English + common Indian financial/utility terms (`bijli`, `khata`, `lakh`, `crore`, `challan`, `upi`, `aadhaar`, `pan`).
- **Unsupported-Language Handling:** `detect_message_language()` inspects Unicode script ranges (Devanagari `hi`, Kannada `kn`, other non-Latin scripts). Non-English inputs return `detected_language`, `language_supported=False`, `analysis_status="unsupported_language"`, and `risk_level="indeterminate"` rather than pretending multilingual evaluation exists.
- **Future Languages:** Kannada and Hindi will be introduced only via separately evaluated language-specific or multilingual models.

## 2. Separation of Concerns
1. **Normalisation & Redaction (`message_analyzer.py`):** Strips zero-width obfuscation, normalises whitespace, and masks OTPs, PINs, PAN, Aadhaar, and account numbers before persistence or logging.
2. **Evidence & Observable Extraction (`indicator_extractor.py`):** Extracts up to `10` embedded URLs (routed to the Stage 03 URL Detector), masked UPI VPAs, masked phone numbers, and `.apk` references.
3. **Context-Aware Rule Evaluation (`message_analyzer.py`, `MESSAGE_RULE_VERSION = "m1-msg-rules-2026.12"`):** Covers fake KYC, bank/RBI/NPCI impersonation, UPI collect lures, OTP/PIN harvesting (while suppressing false positives on defensive bank alerts containing `"Do not share OTP"`), fake customer-care callbacks, courier/parcel customs scams, investment/trading/WFH task scams, lottery/KBC scams, digital arrest coercion, suspicious payment instructions, and unknown app/APK requests.
4. **ML Baseline & Aggregation (`ml_classifier.py`, `risk_aggregator.py`):** Combines rule weights, embedded URL risk, and calibrated `scikit-learn` TF-IDF scores (`m1-msg-tfidf-v1`).
