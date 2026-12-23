# ARTHA Practical Security Policies

These policies apply to all contributors, operators, and institutional pilot environments of ARTHA.

---

## 1. Authentication Policy
- Passwords must be hashed exclusively with **Argon2id** (`artha_guard/security.py`).
- Access tokens must use **HS256** (or approved asymmetric algorithm if migrated via ADR) with short TTLs (15 minutes) and mandatory `sub`, `role`, `type`, `exp`, `iat` claims.
- Refresh tokens must be single-use, hashed with `SHA-256` at rest, and enforce **reuse detection** (replay revokes the session/family).
- Authentication endpoints (`/v1/auth/register`, `/v1/auth/login`, `/v1/auth/refresh`) must remain rate-limited.

## 2. Authorization Policy
- All protected endpoints must validate active user status (`user.status == "active"`) via `get_current_user`.
- Role-restricted actions must use `require_roles(...)` server-side.
- Every user-owned or analyst-scoped resource access must invoke `enforce_ownership()`—never rely on client-side filtering or unverified UUIDs.

## 3. Data Classification Policy
- **Restricted (PII / Financial / Secrets):** Passwords, tokens, `bank_account`, `phone`, `device` identifiers, raw financial transactions, and Evidence Vault files. Must be encrypted at rest or hashed, redacted in logs, and excluded from URLs.
- **Confidential (Investigative):** Alerts, risk assessments, TRACE graphs, case findings, and internal analyst notes. Restricted to authenticated owners/authorized analysts.
- **Internal / Synthetic:** Synthetic pilot datasets (`datasets/pilot/`) and engineering documentation. Must never be mixed with real customer data.

## 4. Encryption Policy
- **In Transit:** TLS 1.2+ (HTTPS) required for all external endpoints and outbound provider connections (`validate_outbound_endpoint` enforces `https`).
- **At Rest:** Evidence Vault files must be sealed with envelope `AES-256-GCM` (`ARTHAENC1`) and bound via AAD (`case_id:stored_name`). Sensitive INTEL identifiers (`bank_account`, `phone`, `device`) must use keyed `HMAC-SHA256` fingerprints and `AES-256-GCM` (`AEAD1:`).

## 5. Key Management Policy
- Development fallback keys are **prohibited** in `staging` and `production` (`evidence_crypto.py` and `artha_intel/crypto.py` raise `RuntimeError` if unset).
- Production KEKs, AEAD keys, HMAC keys, and JWT secrets must be injected from an external KMS / secret manager.
- Keys must be rotated periodically and immediately upon suspected compromise using `rekey` / multi-key keyring support (`ARTHA_EVIDENCE_KEYS_JSON`, `ARTHA_INTEL_HMAC_KEYS`, `ARTHA_INTEL_AEAD_KEYS`).

## 6. Secrets Management Policy
- Zero secrets in Git history, Dockerfiles, or application logs.
- Use `.env.example` for templates only; keep `.env` gitignored.
- Never store encryption keys in the same backup archive as database dumps or `.artha_evidence` files.

## 7. Audit Logging Policy
- Security-relevant events (auth, consent, lifecycle transitions, evidence actions, indicator verification) must call `record_audit_event()` with `correlation_id`.
- Application logs must pass through `RedactingJsonFormatter` / `redact_sensitive_text` to mask bearer tokens, passwords, OTPs, PINs, CVVs, and account numbers.
- Production deployments must ship logs to an external immutable 180-day sink (CERT-In alignment).

## 8. Data Retention Policy
- Audit and security logs: target minimum **180 days** immutable retention in production (CERT-In Directions, 2022).
- Financial connections/transactions: governed by active consent scope, revocation, and user erasure controls (`PATCH/DELETE /v1/users/me`).
- Evidence files: retained under case chain-of-custody until authorized case closure/archival policy applies.

## 9. Secure Coding Policy
- Follow [`SECURE_CODING_STANDARDS.md`](./SECURE_CODING_STANDARDS.md): `BIGINT` integer paise (no floats), ORM parameterization, streaming/magic-byte upload checks, CSV formula neutralization, and SSRF allowlisting.

## 10. Vulnerability Management Policy
- Run `ruff check .`, backend security tests, `npm audit --omit=dev`, and `flutter analyze` before release.
- Track all discovered vulnerabilities and host blockers in [`VULNERABILITY_AND_REMEDIATION_REGISTER.md`](../engineering/VULNERABILITY_AND_REMEDIATION_REGISTER.md) and [`SECURITY_GAP_REGISTER.md`](../assurance/SECURITY_GAP_REGISTER.md).

## 11. Privacy Policy (Technical Controls)
- Enforce explicit purpose-limited consent before financial data ingestion (`verify_active_consent`).
- Mask sensitive identifiers in TRACE/INTEL responses and never represent unverified intelligence or heuristic scores as proof of guilt.
