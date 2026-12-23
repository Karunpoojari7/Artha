# Secure Coding Standards for ARTHA Developers

This guide defines the mandatory engineering practices for building and maintaining ARTHA across the FastAPI backend (`backend/`), Next.js Web Console (`apps/web/`), and Flutter Android app (`apps/mobile/`).

> [!NOTE]
> These standards reflect ARTHA's documented architectural decisions. Before relying on any control in production, verify its implementation in the target module.

---

## 1. Identity, Ownership & Authorization (`artha_guard`)

- **Never trust client-supplied ownership IDs:** Always derive the acting user from the authenticated JWT context (`artha_guard`) on the server. Reject or ignore client-supplied `user_id` / `account_id` overrides.
- **Enforce object-level ownership (BOLA/IDOR protection):** Every read, update, delete, export, or graph query must scope to the authenticated user (or authorized analyst/admin role boundaries via `enforce_ownership()`).
- **Enforce role boundaries server-side:** UI role checks in `apps/web` or `apps/mobile` are for UX only. All sensitive operations (alert lifecycle transitions, case creation, evidence verification, INTEL indicator verification) must enforce RBAC in FastAPI dependencies/services.
- **Preserve audit trails:** Security-relevant actions (login, refresh, revocation, consent changes, lifecycle transitions, evidence custody) must emit immutable audit/event records without silently mutating historical rows.

## 2. Financial Data & Consent Integrity (`artha_connect`)

- **Verify consent before ingestion or processing:** Ordinary API authentication is **not** financial-data consent. Verify active consent status, non-expiry, non-revocation, provider/connection match, and exact scope (`ingest`/`write` vs `read`-only).
- **Use integer paise (`BIGINT`) for all monetary values:** Never use floating-point (`float`) arithmetic for transaction amounts, totals, or balances.
- **Protect CSV & batch ingestion:**
  - Enforce file size limits, row limits, and strict UTF-8 validation.
  - Neutralize spreadsheet formula/macro injection (`=`, `+`, `-`, `@`, tab/CR prefixes) on CSV export/handling.
  - Use nested savepoints / explicit transaction boundaries so duplicate `IntegrityError` handling or batch failures do not corrupt or partially commit an import.

## 3. Intelligence, Detection & Investigation Boundaries (`artha_sentinel`, `artha_trace`, `artha_alert`, `artha_response`, `artha_intel`)

- **No silent guilt declarations:** Risk scores, alerts, and graph links are investigative leads—never present heuristic scores as fraud probabilities or proof of guilt.
- **Preserve causal baselines (`artha_sentinel`):** Immediate transaction assessments must never incorporate future transactions. Keep `immediate`, `evolving`, and `retrospective` assessments distinct and append-only.
- **Separate observed vs. inferred intelligence (`artha_trace`, `artha_intel`):** Never auto-promote unverified external/synthetic indicators to `VERIFIED` without documented reviewer identity, timestamp, reason, and supporting evidence references.
- **Keep internal analyst notes isolated (`artha_alert`, `artha_response`):** Internal investigation comments and custody notes must never leak into customer-facing views or unprivileged responses.

## 4. File Uploads & Evidence Vault (`artha_response`)

- **Store outside web root:** Never serve uploaded evidence files directly from a public static directory.
- **Server-generated filenames only:** Treat original filenames as untrusted metadata. Prevent path traversal, symlink traversal, and collisions.
- **Stream-check size & validate content:** Enforce maximum upload size while streaming, validate MIME type and file magic bytes, and reject malformed/polyglot files.
- **Integrity & encryption:** Compute `SHA-256` over exact stored bytes and encrypt at rest via the `evidence_crypto` envelope (`AES-256-GCM`).

## 5. Outbound Requests & SSRF Prevention (`artha_intel`)

- **Never fetch arbitrary user-supplied URLs:** External intelligence providers must be explicitly allowlisted.
- **Enforce transport guards:** Block private/loopback/link-local/reserved IP ranges (including after DNS resolution to prevent DNS rebinding), disable unsafe redirects, and enforce strict connect/read timeouts and response size caps.

## 6. Frontend (`apps/web`) & Mobile (`apps/mobile`) Hygiene

- **No sensitive tokens in `localStorage` or logs:**
  - Web Console: keep access tokens in memory; rely on `HttpOnly` refresh cookies where configured.
  - Mobile App: use encrypted `SecureTokenStore` (never plain `SharedPreferences`); keep `allowBackup=false` and `usesCleartextTraffic=false` in Android manifest.
- **Maintain security headers & CSP:** Do not weaken Next.js security headers or Content Security Policy rules.
- **Redact PII in logs:** Backend structured JSON logging must redact tokens, passwords, and sensitive financial identifiers.
