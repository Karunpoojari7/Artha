# ARTHA Milestone 14.1 Review — Intelligence Security Hardening

**Commit Target:** `security(intel): harden intelligence verification and data protection`  
**Branch:** `main` (following `eddfb84`)

---

## 1. Summary

- Upgraded `IntelIndicator` fingerprinting to keyed HMAC-SHA256 with multi-key rotation and legacy SHA-256 read compatibility (`crypto.py`).
- Added AES-256-GCM authenticated encryption at rest (`AEAD1:...`) for sensitive indicator types (`bank_account`, `phone`, `device`).
- Enforced evidence-backed verification (`reason` + supporting evidence/basis), immutable origin provenance, and concurrency-safe conditional lifecycle updates.
- Hardened `IntelContextRelationship` against stale/rejected indicators and flagged contradictory relationships.
- Enhanced Web INTEL UI (`apps/web/src/app/intel/page.tsx`) with provenance, verification basis/reason inputs, reviewer history, and contradiction flags; kept Mobile read-only.
- PostgreSQL 16 (`com.docker.service` stopped) and Android APK build (Android SDK absent) remain blocked on host.
