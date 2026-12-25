# ARTHA Model 1 — Scam Detection Engine: Architecture

**Status:** Proposed Architecture (Awaiting Approval — Not Yet Implemented)  
**Module Target:** `backend/app/modules/artha_scam_detection/`  

---

## 1. Design Principles

1. **Zero Blind Fetching:** Model 1 must **never** issue HTTP requests to arbitrary user-submitted URLs in the initial system. Analysis relies on offline lexical/structural parsing, statistical/ML scoring, and allowlisted threat-intelligence lookups.
2. **Modular Monolith Consistency:** Integrate into `backend/app/main.py` (`v1_router`) reusing `artha_guard`, `core/database.py`, `core/rate_limit.py`, `core/errors.py`, and `artha_intel` SSRF/DNS-rebinding guards.
3. **Rule + Statistical/ML Baseline First:** Use deterministic rules, domain/lexical heuristics, and lightweight `scikit-learn` TF-IDF/logistic-regression or calibrated linear baselines before considering any external LLM.
4. **Explainability & Uncertainty:** Every assessment must emit structured evidence indicators, human-readable explanations, calibrated confidence/uncertainty states, and safe next-action guidance.

---

## 2. High-Level Pipeline

```
Client (Web / Mobile)
  │  POST /v1/scam-detection/{url | message | analyze}
  ▼
FastAPI Router (artha_guard Auth + DistributedRateLimiter + Pydantic Bounds)
  │
  ├─► 1. URL Parser & Canonicaliser (RFC 3986 + IDNA/Punycode + Homoglyph Check)
  ├─► 2. URL Lexical & Hostname Analyser (entropy, IP-literal, lookalikes, shorteners)
  ├─► 3. Threat-Intel Adapter (allowlisted providers via validate_outbound_endpoint)
  ├─► 4. Message Text Analyser (PII masking, urgency/coercion, credential/OTP lures)
  ├─► 5. Indicator Extractor (URLs, UPI IDs, phones, domains, brand impersonation)
  └─► 6. URL & Message ML Classifiers (calibrated scikit-learn baseline + version tag)
          │
          ▼
      7. Evidence-Based Risk Aggregator (weighted fusion + uncertainty calibration)
          │
          ▼
      8. Explanation & Action Generator (safe user guidance + reason codes)
          │
          ▼
      9. Persistence & Audit (ScamScan, ScamScanIndicator, AuditEvent)
```

---

## 3. Independent Component Specifications

### 3.1 URL Parsing & Normalisation (`url_normalizer.py`)
- Validates scheme (`http`, `https`, or explicit scheme-less host normalization rejection/flagging), length bounds, port range, and absence of embedded credentials (`user:pass@host`) or control characters.
- Normalises hostnames via lowercase + strict IDNA (`idna` codec) conversion, retaining both `unicode_host` and `punycode_host` (`xn--...`) and flagging mixed-script / confusable Unicode characters.
- Strips tracking noise only for hash/lookup canonicalisation while preserving original path/query structure for lexical inspection.
- Computes `url_sha256` (or keyed HMAC fingerprint) for deduplicated threat-intel caching without storing raw sensitive query tokens unnecessarily.

### 3.2 URL Lexical & Hostname Analyser (`url_lexical.py`)
- Extracts deterministic, explainable features without network calls:
  - IPv4/IPv6 literal hostnames, hex/octal/dword IP obfuscation.
  - Subdomain depth, label count, domain length, digit ratio, hyphen density, Shannon entropy of hostname/path.
  - Suspicious TLDs, known URL shorteners, `@` authority confusion, double extensions, misleading brand tokens (`sbi`, `hdfc`, `icici`, `paytm`, `phonepe`, `npci`, `upi`, `uidai`, `kyc`) in non-authoritative subdomains/paths.
  - Punycode/IDN homoglyph presence.

### 3.3 Threat-Intelligence Provider Integration (`threat_intel_adapter.py`)
- Reuses `validate_outbound_endpoint()` and `ProviderConfig` / `ProviderHealthState` from `app.modules.artha_intel.provider`.
- Supports deterministic synthetic/local reputation providers in `development`/`test` and allowlisted external feeds (domain/host reputation, URL hash lookup) in configured environments.
- Strict data minimisation: sends **only** normalised domain/host or SHA-256 URL prefix/hash to external providers—never full query strings containing user tokens/PII and never raw message bodies.
- Degrades gracefully (`provider_status = "unavailable" | "degraded"`) without failing the offline detection pipeline.

### 3.4 Message Text Analyser (`message_analyzer.py`)
- Normalises whitespace, zero-width characters, and homoglyph obfuscation in SMS/WhatsApp/email/chat text.
- Redacts/masks detected sensitive user PII (OTPs, PINs, Aadhaar/PAN-like tokens, 9–18 digit account/card numbers) before persistence or logging.
- Evaluates India-first scam taxonomy patterns:
  - KYC/PAN/Aadhaar suspension threats.
  - Electricity/gas/challan/fastag disconnection urgency.
  - Fake RBI/bank/NPCI impersonation, screen-sharing/remote-access app lures (`AnyDesk`, `TeamViewer`, `QuickSupport`).
  - Investment/task/parcel/customs/digital-arrest coercion patterns.
  - Requests for OTP, UPI PIN, MPIN, CVV, or collect-request approval.

### 3.5 Suspicious Indicator Extraction (`indicator_extractor.py`)
- Extracts and classifies embedded observables from messages:
  - URLs (routed through Component 3.1 + 3.2 + 3.3).
  - UPI VPAs (`name@bankhandle`), Indian mobile numbers, masked/unmasked bank identifiers, and suspicious executable/APK references.
- Produces structured `ExtractedIndicator` objects with `indicator_type`, `masked_value`, `fingerprint`, and `severity`.

### 3.6 URL & Message ML Classifiers (`ml_classifier.py`)
- Uses `scikit-learn` + `numpy` (already in `backend/pyproject.toml`):
  - **URL Classifier:** Calibrated linear/logistic model over lexical feature vector + character n-gram TF-IDF on normalised host/path.
  - **Message Classifier:** Calibrated `TfidfVectorizer` (word + char_wb n-grams) + `LogisticRegression` / `CalibratedClassifierCV` trained on curated synthetic scam/benign corpora.
- Explicit model metadata: `model_version`, `feature_schema_version`, and `ml_status` (`ready` | `fallback_rules_only`).
- If model artifacts are absent or input is out-of-distribution/too short, explicitly reports fallback without fabricating ML probabilities.

### 3.7 Evidence-Based Risk Aggregator (`risk_aggregator.py`)
- Combines rule signals, lexical/message indicators, threat-intel hits, and ML probabilities into:
  - `risk_score` (`0`–`100` integer).
  - `risk_level`: `low` | `medium` | `high` | `critical` | `indeterminate`.
  - `confidence`: `0.0`–`1.0` plus `uncertainty_reason` when evidence is sparse (e.g., short ambiguous text, unavailable threat-intel, conflicting signals).
- Deterministic rules can elevate critical threats (e.g., verified malicious host or explicit OTP/PIN theft + fake bank domain) regardless of ML score.

### 3.8 Explanation & Next-Action Generator (`explainer.py`)
- Generates non-alarmist, evidence-backed explanations referencing only observed indicators and rule/ML factors.
- Maps `risk_level` and scam category to concrete **Safe Next Actions** (e.g., "Do not click the link or share OTP/UPI PIN", "Verify via official bank app or `1930` / `cybercrime.gov.in`", "Block sender and report").
- Never executes or renders untrusted message instructions (prompt-injection safe by construction).

### 3.9 User Feedback & Scan History (`service.py`, ORM)
- Persists scan summaries owned by `current_user.id` (`ScamScan`, `ScamScanIndicator`, `ScamScanFeedback`).
- Stores redacted/masked previews and keyed fingerprints rather than raw unredacted PII.
- Supports paginated user-scoped scan history (`GET /v1/scam-detection/history`) and analyst/user feedback (`false_positive`, `false_negative`, `confirmed_scam`, `confirmed_safe`) for offline model evaluation.
