# ARTHA Controlled Pilot Readiness Checklist

**Verdict:** **NOT YET READY FOR EXTERNAL PILOT — CONDITIONAL ON POSTGRESQL & ANDROID SDK VERIFICATION**

| # | Gate | Status | Evidence / Notes |
|---|---|---|---|
| 1 | Backend unit & integration tests (SQLite) | **PASS** | `pytest ../tests` (79 passed, 2 PG-gated skipped; 550-tx holdout F1=0.992; 3-stage evolving F1=0.9600; infra & Redis rate-limit fallback verified) |
| 2 | Web Console tests, lint & production build | **PASS** | Vitest (15/15) + ESLint 9 + Next.js 16.5.3 build (11/11) + Playwright live E2E + CSP/security headers |
| 3 | Mobile static analysis & unit/widget tests | **PASS** | `flutter analyze` (0 issues) + `flutter test` (6/6) |
| 4 | PostgreSQL 16 migrations (`0001`–`0009`) & regression | **BLOCKED** | `com.docker.service` stopped (`npipe:////./pipe/dockerDesktopLinuxEngine` absent) |
| 5 | PostgreSQL + Evidence Vault backup/restore drill | **BLOCKED** | Pending PostgreSQL container startup |
| 6 | Android APK debug & release compilation | **BLOCKED** | Android SDK not installed on host |
| 7 | `npm audit --omit=dev` prod dependency scan | **PASS** | **0 vulnerabilities** (`next@16.5.3` / `postcss` patched) |
| 8 | Evidence encryption at rest (local AEAD) | **PASS** | `AES-256-GCM` (`ARTHAENC1`) + key rotation verified; KMS adapter deferred |
| 9 | Multi-organization tenant isolation | **DESIGNED** | ADR-012 authored (`ARTHA_MULTI_TENANCY_ARCHITECTURE.md`); migration pending approval |
