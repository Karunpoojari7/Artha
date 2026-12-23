# ARTHA Security Gap Register

Tracks known security, infrastructure, and operational gaps separating the current codebase from an external institutional pilot or production deployment.

| Gap ID | Severity | Domain | Weakness / Gap | Evidence | Recommended Remediation | Status |
| --- | --- | --- | --- | --- | --- | --- |
| `GAP-01` | **High** | Infrastructure / DB | PostgreSQL 16 migrations, concurrency, and backup/restore not executed live on host | `com.docker.service` stopped (`ARTHA_POSTGRESQL16_EXECUTION_REPORT.md`) | Start Docker Desktop or provision PostgreSQL 16; run Alembic `0001`–`0009`, `test_postgresql_readiness.py`, and backup/restore drill | **Open (Host Blocker)** |
| `GAP-02` | **Medium** | Mobile (`apps/mobile`) | Android APK compilation and release signing not verified on host | Android SDK absent (`ARTHA_ANDROID_BUILD_VERIFICATION.md`) | Install Android SDK / CI runner; build & verify signed release APK with `usesCleartextTraffic=false` | **Open (Host Blocker)** |
| `GAP-03` | **High** | Key Management | External KMS / secret manager not yet wired; local env vars only | `evidence_crypto.py` & `artha_intel/crypto.py` | Integrate AWS KMS / HashiCorp Vault / Azure Key Vault for `ARTHA_JWT_SECRET_KEY`, `ARTHA_EVIDENCE_KEYS_JSON`, `ARTHA_INTEL_*_KEYS` | **Open (Deployment)** |
| `GAP-04` | **Medium** | Rate Limiting | Multi-worker rate limiting falls back to per-process memory if `ARTHA_REDIS_URL` is unset | `backend/app/core/rate_limit.py` (`DistributedRateLimiter`) | Enforce `ARTHA_REDIS_URL` in staging/production startup checks and test under multi-worker Uvicorn/Gunicorn | **Open (Deployment)** |
| `GAP-05` | **Medium** | Logging / CERT-In | No centralized 180-day immutable log sink or NTP drift verification | `ARTHA_INDIA_REGULATORY_READINESS.md` | Ship `RedactingJsonFormatter` stdout logs to immutable SIEM/object lock storage with 180-day retention | **Open (Ops/SecOps)** |
| `GAP-06` | **Medium** | Multi-Tenancy | Current isolation is user-scoped (`enforce_ownership`); multi-org tenant isolation is designed but not implemented | `ARTHA_MULTI_TENANCY_ARCHITECTURE.md` | Implement organization/tenant membership & DB isolation before multi-institution shared hosting | **Open (Architecture)** |
| `GAP-07` | **Low** | Transport / TLS | `SecurityHeadersMiddleware` sets defensive headers but HSTS is not set at app layer | `backend/app/core/security.py` | Terminate TLS at reverse proxy/ingress with HSTS (`Strict-Transport-Security`) | **Open (Deployment)** |
