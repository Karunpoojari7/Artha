# ARTHA Model 1 — Scam Detection Engine: API Contracts

**Base Prefix:** `/v1/scam-detection` (mounted on `v1_router` in `backend/app/main.py`)  
**Authentication:** Bearer JWT (`get_current_user` from `artha_guard`) required on all endpoints.  
**Error Envelope:** Standard `ArthaError` payload `{ "error": { "code", "message", "correlation_id" } }`.

---

## 1. Common Response Metadata & Enums

- **`risk_level`:** `"low" | "medium" | "high" | "critical" | "indeterminate"`
- **`uncertainty_state`:** `"sufficient_evidence" | "insufficient_evidence" | "conflicting_signals" | "provider_degraded"`
- **`model_info`:**
  ```json
  {
    "engine_version": "m1-1.0.0",
    "ruleset_version": "m1-rules-2026.12",
    "url_model_version": "m1-url-tfidf-v1",
    "message_model_version": "m1-msg-tfidf-v1",
    "ml_status": "ready"
  }
  ```
- **`indicator` item:**
  ```json
  {
    "code": "IDN_HOMOGLYPH",
    "category": "url_lexical",
    "severity": "high",
    "title": "Unicode lookalike domain detected",
    "evidence": "Punycode host xn--sbi-xyz.example differs from ASCII brand token",
    "weight": 28
  }
  ```
- **`recommended_action` item:**
  ```json
  {
    "priority": 1,
    "action_code": "DO_NOT_OPEN_LINK",
    "label": "Do not open this link or enter credentials",
    "details": "Verify account alerts directly inside your official bank mobile app."
  }
  ```

---

## 2. Endpoints

### 2.1 `POST /v1/scam-detection/url`
Analyse a single suspicious URL without fetching it.

- **Rate Limit:** `30` requests / `60s` per user (`DistributedRateLimiter`).
- **Request Validation:**
  ```json
  {
    "url": "https://sbi-kyc-update.example/login",
    "context_source": "manual_input",
    "include_threat_intel": true
  }
  ```
  - `url`: `str`, `min_length=4`, `max_length=2048`, stripped, rejects NUL/control characters.
  - `context_source`: `"manual_input" | "sms" | "whatsapp" | "email" | "qr_code" | "browser"` (optional, default `"manual_input"`).
  - `include_threat_intel`: `bool` (default `true`).
- **Response (`200 OK`):**
  ```json
  {
    "scan_id": "uuid",
    "scan_type": "url",
    "created_at": "2026-12-25T08:25:00Z",
    "normalized_url": {
      "scheme": "https",
      "ascii_host": "sbi-kyc-update.example",
      "unicode_host": "sbi-kyc-update.example",
      "is_idn": false,
      "path_redacted": "/login",
      "url_fingerprint": "hmac_sha256_hex"
    },
    "risk_score": 82,
    "risk_level": "critical",
    "confidence": 0.91,
    "uncertainty_state": "sufficient_evidence",
    "scam_category": "credential_phishing",
    "indicators": [],
    "threat_intel_summary": {
      "checked": true,
      "status": "completed",
      "matches": 1,
      "provider_ids": ["synthetic_url_rep"]
    },
    "summary_explanation": "High-risk phishing indicators: bank brand impersonation in non-official domain.",
    "recommended_actions": [],
    "model_info": {}
  }
  ```

---

### 2.2 `POST /v1/scam-detection/message`
Analyse a digital message (SMS, WhatsApp, email snippet, chat) and extract/score embedded URLs & indicators.

- **Rate Limit:** `20` requests / `60s` per user.
- **Request Validation:**
  ```json
  {
    "message_text": "Dear customer, your KYC is expired. Update immediately at http://bit.ly/demo or share OTP.",
    "channel": "sms",
    "sender_label": "VM-BANKXX",
    "include_threat_intel": true
  }
  ```
  - `message_text`: `str`, `min_length=3`, `max_length=10000`.
  - `channel`: `"sms" | "whatsapp" | "email" | "telegram" | "voice_transcript" | "other"` (default `"other"`).
  - `sender_label`: optional `str`, `max_length=128`.
- **Response (`200 OK`):**
  - Returns `scan_id`, `scan_type: "message"`, `risk_score`, `risk_level`, `confidence`, `uncertainty_state`, `scam_category`, `redacted_preview` (first 240 chars with OTPs/account numbers masked), `extracted_urls` (each with normalised host & risk), `extracted_indicators` (UPI IDs, phones, etc.), `indicators`, `summary_explanation`, `recommended_actions`, and `model_info`.

---

### 2.3 `POST /v1/scam-detection/analyze`
Combined analysis when a user submits both a message and an explicit URL or QR payload together.

- **Rate Limit:** `20` requests / `60s` per user.
- **Request Validation:**
  - `url`: optional `str` (`max_length=2048`).
  - `message_text`: optional `str` (`max_length=10000`).
  - `channel`: optional `str`.
  - `include_threat_intel`: `bool` (default `true`).
  - Model validator enforces at least one of `url` or `message_text` is non-empty (`422 VALIDATION_ERROR` otherwise).
- **Response (`200 OK`):**
  - Unified risk assessment fusing URL analysis, message analysis, and cross-signal correlation (e.g., urgency message + newly observed lookalike URL).

---

### 2.4 `GET /v1/scam-detection/history`
Paginated scan history scoped strictly to `current_user.id` (analysts/admins may optionally filter `scope=all` only if explicitly authorized in future policy; default is owner-only).

- **Query Parameters:**
  - `limit`: `int` (`1`–`100`, default `20`).
  - `offset`: `int` (`>= 0`, default `0`).
  - `scan_type`: optional `"url" | "message" | "combined"`.
  - `risk_level`: optional `"low" | "medium" | "high" | "critical" | "indeterminate"`.
- **Response (`200 OK`):**
  ```json
  {
    "items": [],
    "total": 0,
    "limit": 20,
    "offset": 0
  }
  ```

---

### 2.5 `GET /v1/scam-detection/scans/{scan_id}`
Retrieve full assessment details for a single scan owned by `current_user.id` (enforced via `enforce_ownership`).

---

### 2.6 `POST /v1/scam-detection/scans/{scan_id}/feedback`
Submit user or analyst ground-truth feedback on a scan.

- **Rate Limit:** `30` requests / `60s` per user.
- **Request Validation:**
  ```json
  {
    "label": "confirmed_scam",
    "reason_code": "phishing_link",
    "notes": "Verified fraudulent bank SMS"
  }
  ```
  - `label`: `"confirmed_scam" | "confirmed_safe" | "false_positive" | "false_negative" | "unsure"`.
  - `reason_code`: optional `str` (`max_length=64`).
  - `notes`: optional `str` (`max_length=1000`, redacted before persistence/logging).
- **Response (`201 Created`):**
  - Returns `feedback_id`, `scan_id`, `label`, `created_at`.

---

## 3. Standard Error Responses

| HTTP Status | `error.code` | Cause |
| :--- | :--- | :--- |
| `401` | `AUTHENTICATION_REQUIRED` / `INVALID_TOKEN` | Missing/invalid Bearer JWT |
| `403` | `FORBIDDEN` | Cross-user scan access or insufficient role |
| `404` | `SCAN_NOT_FOUND` | Unknown `scan_id` |
| `422` | `VALIDATION_ERROR` | Oversized input, invalid URL syntax, missing required fields |
| `429` | `RATE_LIMIT_EXCEEDED` | Per-user sliding-window limit exceeded |
| `503` | `RATE_LIMITER_UNAVAILABLE` | Redis unavailable in staging/production |
