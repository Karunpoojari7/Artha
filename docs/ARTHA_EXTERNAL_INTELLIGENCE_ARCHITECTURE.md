# ARTHA External Intelligence Architecture (Milestone 15)

**Module:** `backend/app/modules/artha_intel/` (`provider.py`, `provider_service.py`, `context_service.py`, `crypto.py`, `router.py`, `schemas.py`)  
**Preserved Migrations:** `0001`–`0009` (no breaking schema changes required)

---

## 1. Existing Architecture Summary (Milestone 14 / 14.1)

- **Storage (`0008` + `0009`):** `IntelAnalysis`, `IntelFinding`, `IntelCorrelation`, `IntelRecommendation`, `IntelReviewEvent`, `IntelIndicator`, `IntelContextRelationship`, `IntelIndicatorEvent`.
- **Cryptography (`crypto.py`):** Keyed HMAC-SHA256 fingerprints with multi-key rotation and AES-256-GCM (`AEAD1:...`) encryption at rest for `bank_account`, `phone`, and `device`.
- **Cross-Module Integration:** Non-mutating SENTINEL context (`GET /v1/intel/sentinel/{id}/context`), contextual TRACE relationships (`GET /v1/intel/trace/context`), ALERT enrichment (`GET /v1/intel/alerts/{id}/context`), and RESPONSE case linkage (`POST /v1/intel/indicators/{id}/link-case`).

---

## 2. Milestone 15 Extensions

1. **Allowlisted Provider Registry (`provider.py`):**
   - `synthetic_infra_v1` (IP/domain/hosting/ASN)
   - `synthetic_threat_feed_v1` (threat indicator feed)
   - `synthetic_fraud_intel_v1` (synthetic financial fraud intelligence)
2. **Secure Transport & Guardrails (`provider.py`):**
   - Allowlist-only endpoints (HTTPS required, no arbitrary user URLs), DNS resolution private-IP / rebinding checks, redirect rejection, timeouts, max response byte limits, rate/retry limits, protected credentials, and health tracking.
3. **Multi-Source Correlation & Conflict Resolution (`provider_service.py`):**
   - Evaluates multiple providers, preserves per-source provenance, flags conflicts (`conflict_detected`), excludes/flags expired observations, and aggregates confidence via documented reliability-aware rules rather than naive averaging.
