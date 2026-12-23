# ARTHA Security Architecture Overview (Institutional Reviewers)

> [!IMPORTANT]
> This overview describes ARTHA's documented security architecture and design principles. It is **not** a certification or proof of compliance; controls are subject to source-code and live-environment verification.

---

## 1. Platform Design Principles

1. **Synthetic-Data-First Validation:** Development and pilot validation datasets are synthetic Indian financial scenarios (`datasets/pilot/`). No real customer financial data or live bank credentials are embedded in the repository.
2. **Non-Accusatory Intelligence:** Risk scores (`artha_sentinel`), relationship graphs (`artha_trace`), alerts (`artha_alert`), and intelligence indicators (`artha_intel`) are structured investigative leads—never automated declarations of guilt.
3. **Separation of Concerns Across 7 Modules:**
   - **GUARD (`artha_guard`):** Identity, Argon2id credentials, HS256 JWTs, rotating refresh tokens, RBAC, ownership enforcement, and audit events.
   - **CONNECT (`artha_connect`):** Explicit consent management (scope, expiry, revocation), CSV/batch validation, and canonical integer-paise (`BIGINT`) transaction ingestion.
   - **SENTINEL (`artha_sentinel`):** Causal `immediate`, `evolving`, and `retrospective` risk scoring with append-only assessment history.
   - **TRACE (`artha_trace`):** User-scoped financial relationship graph and bounded money-trail traversal.
   - **ALERT (`artha_alert`):** Idempotent alert correlation, server-side lifecycle state machine, and analyst assignment.
   - **RESPONSE (`artha_response`):** Investigation case management, encrypted Evidence Vault (`AES-256-GCM` + `SHA-256`), and chain-of-custody tracking.
   - **INTEL (`artha_intel`):** Protected sensitive indicator fingerprinting (`HMAC-SHA256`), at-rest encryption (`AES-256-GCM`), SSRF-guarded provider framework, and evidence-backed verification.

## 2. Defense-in-Depth Layers

- **Edge & Transport:** Rate limiting (`DistributedRateLimiter`), security headers/CSP, and Android `usesCleartextTraffic=false` / `allowBackup=false`.
- **Application & Authorization:** Server-side RBAC (`analyst`/`admin`), object-level `enforce_ownership()`, and explicit consent-scope enforcement.
- **Data & Evidence Protection:** Envelope `AES-256-GCM` encryption for Evidence Vault artifacts, `AEAD1:` encryption and keyed `HMAC-SHA256` for sensitive INTEL identifiers, and `SHA-256` integrity verification.
- **Runtime & Infrastructure:** Non-root FastAPI container, pinned PostgreSQL 16 / Redis 7 images, and least-privilege `artha_app` database role design.

## 3. Known Deployment Prerequisites

Before an external institutional pilot or production deployment:
1. Execute full Alembic migrations (`0001`–`0009`), concurrency tests, and backup/restore drills against a live **PostgreSQL 16** instance.
2. Complete **Android SDK** APK build and signing verification for `apps/mobile`.
3. Provision an external **KMS / secret manager** for JWT, Evidence Vault, and INTEL keys, plus **Redis** (`ARTHA_REDIS_URL`) for multi-worker rate limiting and a centralized **180-day immutable log sink**.
