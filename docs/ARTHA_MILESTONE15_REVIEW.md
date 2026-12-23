# ARTHA Milestone 15 Review — External Intelligence Integration

**Commit Target:** `feat(intel): integrate secure external intelligence providers`  
**Branch:** `main` (following `f10f301`)

---

## 1. Summary

- Implemented allowlisted provider registry (`synthetic_infra_v1`, `synthetic_threat_feed_v1`, `synthetic_fraud_intel_v1`) and `ProtectedProviderTransport` with SSRF, DNS rebinding, redirect, timeout, size-cap, rate-limit, and credential hygiene controls (`provider.py`).
- Implemented multi-source correlation, stale filtering, and non-averaging conflict detection (`provider_service.py`, `GET /v1/intel/providers`, `POST /v1/intel/providers/query`).
- Extended Web INTEL UI (`apps/web/src/app/intel/page.tsx`) with provider status badges and `Compare Sources` multi-provider comparison; kept Mobile read-only.
- PostgreSQL 16 (`com.docker.service` stopped) and Android APK build (Android SDK absent) remain blocked on host.
