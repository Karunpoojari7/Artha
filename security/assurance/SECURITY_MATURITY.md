# ARTHA Security Maturity Assessment (0–5 Scale)

**Scale:** `0` = Non-existent · `1` = Ad-hoc · `2` = Defined · `3` = Implemented & Unit-Tested (Local/SQLite) · `4` = Live-Infra & Multi-Worker Verified · `5` = Continuously Audited & Production-Certified.

> [!NOTE]
> Scores below reflect **actual verified evidence** as of Milestone 19. No domain is rated `4` or `5` while live PostgreSQL 16 execution, Android APK signing, and external KMS/SIEM integration remain pending.

| Security Domain | Maturity (0–5) | Evidence Basis | Key Blocker to Next Level |
| --- | --- | --- | --- |
| **Authentication & Session Security** | **3.5** | Argon2id, HS256 JWT, rotating refresh tokens + reuse detection, rate limiting (`artha_guard`) | Live Redis multi-worker verification & external KMS for JWT secret |
| **Authorization & Ownership (RBAC / BOLA)** | **3.5** | `require_roles` + `enforce_ownership()` verified across all 7 module services & security tests | Multi-organization tenant isolation (`ARTHA_MULTI_TENANCY_ARCHITECTURE.md`) implementation |
| **Financial Data & Consent Integrity** | **3.5** | `verify_active_consent`, `BIGINT` paise, CSV formula neutralization, savepoint rollback (`artha_connect`) | Live PostgreSQL 16 concurrency & migration verification |
| **Cryptography & Key Management** | **3.0** | Envelope `AES-256-GCM` (`ARTHAENC1`), INTEL keyed `HMAC-SHA256` & `AEAD1:`, prod fallback blocking | External KMS integration & key-rotation operational runbooks in live staging |
| **Evidence Integrity & Custody** | **3.5** | Magic-byte/PDF checks, path-traversal/symlink guards, atomic writes, `SHA-256` + `AES-256-GCM` | Shared encrypted object storage for multi-node deployments |
| **Threat Intel & SSRF Protection** | **3.5** | HTTPS allowlist, DNS-rebinding/private-IP block, timeouts/size caps, evidence-backed `VERIFIED` | Live external provider onboarding & signed feed verification |
| **Audit Logging & Redaction** | **3.0** | `record_audit_event`, `correlation_id_ctx`, `RedactingJsonFormatter` | Centralized 180-day immutable SIEM/log sink & NTP audit |
| **Client Security (Web & Mobile)** | **3.0** | In-memory tokens, security headers/CSP, `npm audit` clean, `SecureTokenStore`, `allowBackup=false` | Android SDK installation & signed APK verification |
| **Infrastructure & Deployment Security** | **2.0** | `docker-compose.yml`, non-root container, `init.sql` (`artha_app`), `test_postgresql_readiness.py` | Docker daemon stopped on host; PostgreSQL 16 runtime & backup/restore execution pending |
| **Incident Response & Governance** | **2.5** | Documented IR playbooks, gap register, India DPDP/RBI/CERT-In technical mapping | Tabletop IR exercises & institutional DPO/SecOps operationalization |
