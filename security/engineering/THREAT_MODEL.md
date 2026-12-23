# ARTHA Threat Model

**Scope:** Backend (`artha_guard`, `artha_connect`, `artha_sentinel`, `artha_trace`, `artha_alert`, `artha_response`, `artha_intel`), Web Console (`apps/web`), Mobile App (`apps/mobile`), and Infrastructure (`docker-compose.yml`, `infrastructure/`).

> [!NOTE]
> Mitigations listed below reflect documented Milestone 1–18 controls. Independent source-code verification of each control is tracked in [`CONTROL_CATALOG.md`](./CONTROL_CATALOG.md).

---

## 1. Trust Boundaries

1. **Public Internet / Client -> FastAPI Edge:** Untrusted HTTP/JSON, CSV uploads, evidence file uploads, and authentication requests enter FastAPI behind rate limiting, CORS/security headers, and JWT verification.
2. **FastAPI Service Layer -> Database / Evidence Vault:** Authenticated requests cross into SQLAlchemy ORM models, Alembic-managed tables, and filesystem/encrypted evidence storage (`evidence_crypto`).
3. **FastAPI (`artha_intel`) -> External Intelligence Providers:** Outbound HTTP calls cross into untrusted network space and must pass provider allowlisting, SSRF/DNS-rebinding checks, response size caps, and timeouts.
4. **Web/Mobile Clients -> Local Device Storage:** Browser memory / `HttpOnly` cookies (`apps/web`) and Android `SecureTokenStore` (`apps/mobile`).
5. **Analyst Role vs. Customer / Unprivileged Role:** Strict separation of internal investigation notes, custody trails, and unverified intelligence from non-analyst contexts.

## 2. Threat Actors & Attack Matrix

| Actor | Target Surface | Primary Threats | Documented Mitigations | Open Gaps / Verification Notes |
| --- | --- | --- | --- | --- |
| **External Attacker** | Auth & Public API | Credential stuffing, brute force, JWT `alg=none` bypass, SQLi, XSS, SSRF, DNS rebinding | Argon2id, `PyJWT` HS256 enforcement, `DistributedRateLimiter` on `/login`, `/register`, `/refresh`, ORM parameterization, CSP/security headers, SSRF/private-IP/DNS-rebinding blocks | Multi-worker rate limiting requires Redis (`ARTHA_REDIS_URL`); verify live proxy header handling |
| **Malicious Insider / Cross-Tenant User** | Object & Case APIs | BOLA/IDOR cross-user data access, unauthorized consent reuse, evidence tampering, silent verdict mutation | `enforce_ownership()`, RBAC (`analyst`/`admin`), consent scope/expiry/revocation checks, `SHA-256` + `AES-256-GCM` evidence/INTEL encryption, append-only audit/custody logs | Full multi-organization tenant isolation architecture (`ARTHA_MULTI_TENANCY_ARCHITECTURE.md`) should be verified against target deployment model |
| **Compromised Analyst** | Alerts, Cases & INTEL | Mass export, promoting unverified intel to fact, altering historical risk baselines | Evidence-backed `VERIFIED` guard (reviewer, timestamp, reason, evidence refs), non-mutating SENTINEL `immediate` vs `retrospective` separation, refresh-token reuse detection & session revocation | Central immutable SIEM / 180-day log sink needed for production operations |
| **Supply Chain / Host** | Dependencies & Containers | Vulnerable npm/PyPI packages, unpinned base images, privileged container execution | `npm audit --omit=dev` (0 vulns reported), non-root `artha` container user, pinned `postgres:16-alpine` / `redis:7-alpine` | Live PostgreSQL 16 runtime & Android APK build remain blocked/unverified on current host |

## 3. High-Risk Abuse Cases Requiring Source Verification

1. **Consent Bypass (`artha_connect`):** Ensuring `read`-only consent cannot trigger CSV import or synthetic/manual transaction ingestion.
2. **Causal Leakage (`artha_sentinel`):** Ensuring `immediate` assessments strictly exclude future transactions and tie-break equal timestamps deterministically.
3. **Evidence Vault Traversal & Orphaned State (`artha_response`):** Ensuring streaming size caps, magic-byte validation, atomic writes, and DB/filesystem consistency on failure.
4. **SSRF & Redirect Bypass (`artha_intel`):** Ensuring DNS resolution checks cannot be bypassed via HTTP redirects or IPv6/mapped IPv4 literals.
