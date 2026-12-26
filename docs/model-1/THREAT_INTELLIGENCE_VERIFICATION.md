# ARTHA Model 1 — Threat Intelligence Verification

**Date:** 2026-12-26  
**Implementation:** `backend/app/modules/artha_scam_detection/threat_intel_adapter.py`

---

## 1. Current Provider Status
- **Configured Provider:** `ARTHA_SCAM_THREAT_INTEL_PROVIDER=mock` (`SyntheticMockThreatIntelProvider`, `is_synthetic=True`).
- **Live External Credentials:** None configured in `.env`. No synthetic feed result is represented as live external intelligence.
- **Privacy Controls:** `HttpThreatIntelProvider` sends only `host` and `sha256_prefix` (`url_fingerprint[:16]`) over allowlisted HTTPS (`validate_outbound_endpoint`, `follow_redirects=False`, timeout `2.0s`, TTL cache `300s`, rate limit `60/min`). Private message bodies are **never** sent to external providers.
- **Degradation Handling:** Missing credentials, timeouts, HTTP 429/5xx, or invalid JSON set `status="unavailable"` or `"degraded"` and `uncertainty_state="provider_degraded"`, preventing a fake clean verdict.
