# ARTHA Controlled Pilot Readiness Checklist

**Verdict:** **NOT YET READY FOR EXTERNAL PILOT — CONDITIONAL ON POSTGRESQL & ANDROID SDK VERIFICATION**

| # | Gate | Status | Evidence / Notes |
|---|---|---|---|
| 1 | Backend unit & integration tests (SQLite) | **PASS** | `pytest ../tests` (all 7 modules + security suites) |
| 2 | Web Console tests, lint & production build | **PASS** | Vitest + ESLint + `next build` + CSP/security headers |
| 3 | Mobile static analysis & unit/widget tests | **PASS** | `flutter analyze` (0 issues) + `flutter test` (6/6) |
| 4 | PostgreSQL 16 migrations (`0001`–`0008`) & regression | **BLOCKED** | Docker Desktop `com.docker.service` stopped on host |
| 5 | PostgreSQL + Evidence Vault backup/restore drill | **BLOCKED** | Pending PostgreSQL container startup |
| 6 | Android APK debug & release compilation | **BLOCKED** | Android SDK not installed on host |
| 7 | `npm audit` prod dependency triage | **OPEN** | 1 moderate, 1 high reported in `apps/web` |
| 8 | Multi-organization tenant isolation | **DEFERRED** | Single-org user-scoped model; org ADR needed for multi-bank pilot |
