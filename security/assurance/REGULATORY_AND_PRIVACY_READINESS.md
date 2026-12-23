# Regulatory & Privacy Technical Readiness (India)

> [!IMPORTANT]
> **Disclaimer:** This document is a technical control mapping only. It does **not** constitute legal advice, a DPIA, or regulatory certification. Legal, governance, and infrastructure controls must be reviewed and operated by the deploying institution.

---

## 1. Framework Mapping Summary

| Framework | Relevant Requirement Area | Documented Technical Controls in ARTHA | Operational / Institutional Gaps |
| --- | --- | --- | --- |
| **DPDP Act, 2023** | Purpose-limited consent, user rights (correction/erasure), breach & audit logging | `artha_connect` consent scopes, expiry & immediate revocation; `PATCH/DELETE /v1/users/me`; `AuditEvent` logging; PII redaction in structured logs | Formal DPO governance, institutional privacy notices, and automated retention/erasure schedules (Legal / Ops) |
| **RBI Cyber Security / Account Aggregator** | Strong access control, encryption at rest, tamper-evident auditability | Argon2id, RBAC, `enforce_ownership()`, `AES-256-GCM` (Evidence Vault & INTEL), keyed `HMAC-SHA256`, structured JSON logs | Live PostgreSQL 16 runtime verification, external KMS integration, and external SIEM ingestion (Infra / SecOps) |
| **CERT-In Directions, 2022** | 180-day log retention, synchronized UTC timestamps, incident response | UTC ISO-8601 `AuditEvent` timestamps; `artha_response` case, custody, and incident-response workflows | Centralized 180-day immutable log sink and host/cluster NTP synchronization audit (SecOps) |

## 2. Privacy-by-Design Controls to Verify in Source

1. **Consent Boundary (`artha_connect`):** Verify that expired, revoked, or `read`-only consents cannot ingest transactions.
2. **Identifier Minimization (`artha_trace`, `artha_intel`):** Verify masked account labels in TRACE and keyed HMAC / AEAD encryption for `bank_account`, `phone`, and `device` indicators in INTEL.
3. **Log Redaction (`backend/`):** Verify that authentication tokens, passwords, and sensitive payloads are redacted in structured application logs.
