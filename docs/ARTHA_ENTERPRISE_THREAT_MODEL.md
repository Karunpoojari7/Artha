# ARTHA Enterprise Threat Model

**Date:** 2026-12-23  
**Scope:** Backend (`GUARD`, `CONNECT`, `SENTINEL`, `TRACE`, `ALERT`, `RESPONSE`, `INTEL`), `apps/web`, `apps/mobile`, Database, Evidence Vault.

| Threat Category | Attack Vector / Risk | Existing & Implemented Mitigations | Residual Risk / Gap |
|---|---|---|---|
| **Unauthorized Account Access** | Credential stuffing, brute force | Argon2id password hashing; `SlidingWindowRateLimiter` (`429`) on `/v1/auth/login` | Per-process rate limiter; use Redis-backed limiter for multi-replica pilot |
| **Cross-Tenant / Cross-User Leakage** | BOLA/IDOR across connections, transactions, alerts, cases, intel | Strict `owner_user_id` / `user_id` checks in every service + `enforce_ownership` | Single-org user-scoped model today; institutional multi-tenancy requires ADR + `organizations` table |
| **Privilege Escalation** | Mass-assignment of `role` on signup, calling analyst/admin APIs | `RegisterRequest` forbids extra fields; `require_roles("analyst","admin")` server-side | Ensure initial admin seeding occurs out-of-band, never via public API |
| **Session Compromise** | Stolen refresh token, XSS token theft | Web: in-memory only (zero `localStorage`); Mobile: `EncryptedSharedPreferences`; refresh rotation + reuse family revocation | Web loses session on tab reload; evaluate HttpOnly BFF proxy for pilot |
| **Malicious File Uploads** | Polyglot/executable uploads, path traversal, memory DoS | 64 KB streaming 10 MB cap (`413`), magic-byte/PDF `%%EOF` check, server UUID filenames, symlink guard | Antivirus/CDR scanning not yet integrated |
| **Evidence Tampering** | Silent disk modification of `.artha_evidence/` | SHA-256 verification on download & report generation; append-only custody events | Privileged OS/DBA access can alter local disk/DB; requires WORM/KMS object storage |
| **Database Compromise** | Weak DSNs, unencrypted connections | Pydantic blocks default `CHANGE_ME` JWT secret in `staging`/`production` | PostgreSQL TLS (`sslmode=require`) & least-privilege DB role pending live PG setup |
| **API Abuse / DoS** | Unbounded graph traversal or large query payloads | Bounded hops (`max_hops`), `max_transactions` (5000), pagination limits | Add API gateway/WAF rate limiting before external pilot |
| **Sensitive Data Leakage** | PII/tokens in logs, error tracebacks, or mobile backups | JSON log redaction, sanitized errors, `Cache-Control: no-store`, Android `allowBackup="false"` | Add `FLAG_SECURE` on Android sensitive evidence screens |
| **Supply-Chain Compromise** | Vulnerable npm/pip/pub packages | Lockfiles (`package-lock.json`, `pubspec.lock`), `npm audit` run (1 mod, 1 high in web prod deps) | Remediate/patch npm advisories & add CI `pip-audit` gate |
