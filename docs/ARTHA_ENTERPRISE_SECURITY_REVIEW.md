# ARTHA Enterprise Security Review

**Date:** 2026-12-23  
**Milestone:** 12 — Enterprise Security, Deployment & Pilot Readiness

## 1. Platform-Wide Findings
- **Authentication & Access Control**: Argon2id hashing, 15m JWT access tokens, 7d rotating refresh tokens with reuse-family revocation, active-status enforcement (`user.status == "active"`) on login/refresh/API access, and `SlidingWindowRateLimiter` (`429`) on `/v1/auth/login`.
- **Multi-Tenant / Organization Readiness**: Current data model is **user-scoped** (`user_id` / `owner_user_id`), with `analyst`/`admin` roles able to review cross-user alerts/cases/intel where permitted. Multi-organization institutional isolation (separate tenant boundaries with org-level admins) is **not yet implemented** and requires a dedicated ADR (`organizations` + `org_memberships` + tenant-scoped RLS/service filters) before multi-bank SaaS deployment.
- **Evidence Vault**: Atomic `tempfile` + `os.replace` writes, SHA-256 integrity checks, symlink & traversal guards, and append-only `evidence_custody_events`. Local filesystem storage (`.artha_evidence/`) lacks KMS envelope encryption and WORM immutability.
- **Web & Mobile**: Web (`apps/web/next.config.ts`) now emits `Content-Security-Policy`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy`, and `Permissions-Policy`. Mobile (`apps/mobile`) enforces `android:allowBackup="false"`, `android:usesCleartextTraffic="false"`, and `FlutterSecureStorage`.
