# ARTHA Security Control Catalog

This catalog maps ARTHA's documented security controls to their owning modules and existing regression test suites.

> [!IMPORTANT]
> Status **`Documented (Pending Code Verification)`** means the control is recorded in milestone security reviews and/or covered by SQLite-backed tests, **not** that we have completed the post-foundation line-by-line source audit in this phase.

| Control ID | Module | Control Description | Primary Source Area | Regression Test Reference | Assurance Status |
| --- | --- | --- | --- | --- | --- |
| `CTL-GUARD-01` | `artha_guard` | Argon2id password hashing & HS256 JWT (`alg=none` rejected) | `backend/app/modules/artha_guard/` | `tests/test_artha_guard.py` | Documented (Pending Code Verification) |
| `CTL-GUARD-02` | `artha_guard` | Single-use rotating refresh tokens with reuse detection & disabled-account denial | `backend/app/modules/artha_guard/` | `tests/test_artha_guard.py`, `tests/test_security_assurance_m18.py` | Documented (Pending Code Verification) |
| `CTL-GUARD-03` | `artha_guard` | `DistributedRateLimiter` on `/v1/auth/login`, `/register`, `/refresh` keyed on `client.host` | `backend/app/modules/artha_guard/` | `tests/test_evidence_encryption_and_ratelimit.py`, `tests/test_security_assurance_m18.py` | Documented (Pending Code Verification) |
| `CTL-GUARD-04` | `artha_guard` | Server-side RBAC & `enforce_ownership()` BOLA/IDOR guards + append-only `AuditEvent` | `backend/app/modules/artha_guard/` | `tests/test_artha_guard.py`, `tests/test_enterprise_security.py` | Documented (Pending Code Verification) |
| `CTL-CONN-01` | `artha_connect` | Active consent verification (exact scope, expiry, revocation, provider/connection match) | `backend/app/modules/artha_connect/` | `tests/test_artha_connect_security.py` | Documented (Pending Code Verification) |
| `CTL-CONN-02` | `artha_connect` | CSV size/row limits, UTF-8 validation, formula injection neutralization, deterministic deduplication | `backend/app/modules/artha_connect/` | `tests/test_artha_connect.py`, `tests/test_artha_connect_security.py` | Documented (Pending Code Verification) |
| `CTL-SENT-01` | `artha_sentinel` | Causal feature isolation (`immediate`), non-destructive `evolving`/`retrospective`, integer paise math | `backend/app/modules/artha_sentinel/`, `intelligence/` | `tests/test_artha_sentinel_validation.py`, `tests/test_temporal_detection_and_ablation.py` | Documented (Pending Code Verification) |
| `CTL-TRAC-01` | `artha_trace` | User-scoped graph isolation, bounded hops/paths, masked labels, observed vs inferred separation | `backend/app/modules/artha_trace/`, `intelligence/` | `tests/test_artha_trace_security.py` | Documented (Pending Code Verification) |
| `CTL-ALRT-01` | `artha_alert` | Idempotent ingestion, server-side lifecycle state machine, internal note isolation | `backend/app/modules/artha_alert/` | `tests/test_artha_alert_security.py` | Documented (Pending Code Verification) |
| `CTL-RESP-01` | `artha_response` | Streaming upload size caps, MIME/magic-byte validation, path-traversal protection | `backend/app/modules/artha_response/` | `tests/test_artha_response_security.py` | Documented (Pending Code Verification) |
| `CTL-RESP-02` | `artha_response` | Evidence Vault `AES-256-GCM` (`ARTHAENC1`) + `SHA-256` integrity & chain-of-custody trail | `backend/app/modules/artha_response/` | `tests/test_artha_response_security.py`, `tests/test_evidence_encryption_and_ratelimit.py` | Documented (Pending Code Verification) |
| `CTL-INTL-01` | `artha_intel` | Keyed `HMAC-SHA256` fingerprints + `AES-256-GCM` (`AEAD1:`) with key rotation | `backend/app/modules/artha_intel/` | `tests/test_artha_intel_security_hardening.py` | Documented (Pending Code Verification) |
| `CTL-INTL-02` | `artha_intel` | Allowlisted provider registry, SSRF/DNS-rebinding/redirect/timeout/size-cap guards | `backend/app/modules/artha_intel/` | `tests/test_artha_external_providers.py` | Documented (Pending Code Verification) |
| `CTL-INTL-03` | `artha_intel` | Evidence-backed `VERIFIED` guard & relationship contradiction flagging | `backend/app/modules/artha_intel/` | `tests/test_artha_intel_context.py`, `tests/test_artha_intel_security_hardening.py` | Documented (Pending Code Verification) |
| `CTL-CLNT-01` | `apps/web`, `apps/mobile` | In-memory access tokens, CSP/security headers, `SecureTokenStore`, `allowBackup=false`, `usesCleartextTraffic=false` | `apps/web/`, `apps/mobile/` | Web Vitest/Playwright, Flutter `test`/`analyze` | Documented (APK Build Blocked on Host) |
| `CTL-INFR-01` | `infrastructure/` | Non-root container user, pinned Postgres 16/Redis 7 images, least-privilege DB role (`artha_app`) | `docker-compose.yml`, `infrastructure/` | `tests/test_infrastructure_and_deployment.py`, `tests/test_postgresql_readiness.py` | Blocked on Host (Docker Daemon Stopped) |
