# ARTHA Enterprise Threat Model (Milestone 18)

**Scope:** GUARD, CONNECT, SENTINEL, TRACE, ALERT, RESPONSE, INTEL, Web Console (`apps/web`), Mobile (`apps/mobile`), Infrastructure (`docker-compose.yml`).

---

## 1. Threat Actors & Attack Surfaces

| Actor | Target Surface | Primary Threats | Mitigations Verified |
| --- | --- | --- | --- |
| External Attacker | Auth / API | Credential stuffing, JWT `alg=none`, SQLi, XSS, SSRF | Argon2id, HS256 enforcement, `DistributedRateLimiter` on login/register/refresh, ORM parameterization, CSP/headers, SSRF/DNS-rebinding blocks |
| Malicious Insider | Cross-user / Cross-case | IDOR, unauthorized verification, evidence tampering | `enforce_ownership()`, RBAC (`analyst`/`admin`), SHA-256 + `AES-256-GCM` evidence/INTEL encryption, append-only audit logs |
| Compromised Analyst | Evidence / Alerts / INTEL | Mass export, silent verdict mutation, unverified intel promotion | Evidence-backed `VERIFIED` guard, non-mutating SENTINEL/ALERT/RESPONSE boundaries, session revocation & refresh reuse detection |
| Supply Chain | npm / PyPI / Docker | Vulnerable packages, unpinned containers | `npm audit --omit=dev` (0 vulns), non-root `artha` container user, pinned `postgres:16-alpine` / `redis:7-alpine` |
