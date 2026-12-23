# ARTHA INTEL Security & Privacy Review (Milestone 14)

**Test Suite:** `tests/test_artha_intel_context.py`

---

## 1. Verified Controls

1. **Ownership & RBAC:** Cross-user indicator access (`GET /v1/intel/indicators/{id}`) and cross-user case indicator access (`GET /v1/intel/cases/{id}/indicators`) return `403 FORBIDDEN`. Customer attempts to `VERIFIED`/`REJECTED`/`EXPIRED` indicators return `403 FORBIDDEN`.
2. **Sensitive Identifier Masking:** `bank_account` and `phone` indicators store masked `protected_value` (`****3322`, `987****10`) for search and UI display.
3. **SSRF & URL Validation:** `http(s)://`, `file://`, `localhost.local`, `127.0.0.1`, `192.168.1.10`, and `169.254.169.254` are blocked with `422`.
4. **Duplicate & Stale Handling:** Duplicate indicator fingerprints return `409 DUPLICATE_INDICATOR`; `EXPIRED` lifecycle state and `expires_at` support retention/staleness tracking.
5. **Audit Completeness:** Creation, lifecycle transitions, provider lookups, alert context acknowledgements, and case linkages all emit `intel.*` `AuditEvent` records.
