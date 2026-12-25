# Model 1 — Threat Intelligence Integration & Provider Evaluation

**Implementation:** `backend/app/modules/artha_scam_detection/threat_intel_adapter.py`  
**Live Status:** Mock/Synthetic provider active by default (`ARTHA_SCAM_THREAT_INTEL_PROVIDER=mock`). No live external threat-intel API credentials are configured or claimed as live-tested yet.

---

## 1. Architecture
- `ScamThreatIntelProvider` abstract base class with two implementations:
  1. `SyntheticMockThreatIntelProvider` — Deterministic test/dev provider (`is_synthetic=True`).
  2. `HttpThreatIntelProvider` — Allowlisted HTTPS client reusing `validate_outbound_endpoint()` (SSRF + DNS-rebinding protection), `follow_redirects=False`, configurable timeouts (`ARTHA_SCAM_THREAT_INTEL_TIMEOUT_SECONDS`), retries (`ARTHA_SCAM_THREAT_INTEL_MAX_RETRIES`), response schema validation, and per-provider rate limiting (`ARTHA_SCAM_THREAT_INTEL_RATE_LIMIT_PER_MIN`).
- **TTL Cache & Freshness:** `_ThreatIntelCacheAndLimiter` caches `(provider_id, url_fingerprint)` results for `ARTHA_SCAM_THREAT_INTEL_CACHE_TTL_SECONDS` (default `300s`) and reports `cache_hit` + `freshness_seconds`.
- **Fail-Safe Degradation:** Missing credentials, timeouts, HTTP 429/5xx, malformed JSON, or network failures mark `status="unavailable"` or `"degraded"`, preserve local rule/ML analysis, set `uncertainty_state="provider_degraded"`, and never claim the URL is verified safe.

---

## 2. Commercial Provider Evaluation Matrix

| Provider | Commercial Licence & ToS | Pricing Model | Privacy & Retention | Coverage & Latency | Rate Limits & Fit |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Google Web Risk** | Commercial-ready (Google Cloud ToS) | Per-call / Lookup & Update API tiers | Supports hash-prefix lookup (Update API) to avoid sending raw URLs | High global phishing/malware coverage; low latency | High quota; **preferred** over Safe Browsing for commercial ARTHA |
| **Google Safe Browsing (v4/v5)** | **Non-commercial restriction** in standard ToS | Free tier only for non-commercial use | Update API supports hash-prefix k-anonymity; Lookup sends URL | High coverage; low latency | **Not suitable** for commercial ARTHA startup without enterprise agreement |
| **OpenPhish** | Commercial feed licences required for production | Paid commercial tiers | Local feed ingestion avoids per-user outbound lookups | Focused on active phishing URLs | Zero per-lookup latency when ingested locally |
| **PhishTank** | Community data licence; commercial verification needed | Free API key (rate-limited) / feed | Local feed download avoids outbound per-URL sharing | Community-driven; variable freshness | Suitable as secondary batch feed, not sole real-time dependency |
