# ARTHA Financial Data Privacy Assessment (Milestone 18)

## 1. Data Classification Matrix

| Tier | Examples | Protection Controls |
| --- | --- | --- |
| **Public** | API version, health status (`{"status": "healthy"}`) | No sensitive fields |
| **Internal Operational** | Rule catalog, provider metadata, aggregated metrics | Authenticated access, RBAC |
| **Confidential Investigation** | Alerts, cases, findings, custody events, internal analyst notes | Ownership/RBAC, internal notes hidden from customers |
| **Highly Sensitive Financial & Identity** | Bank account tokens, phone numbers, raw statements, evidence files, credentials | `AES-256-GCM` at rest, `HMAC-SHA256` keyed fingerprints, `Argon2id`, masked `protected_value`, PII redaction in logs |

## 2. Privacy Controls Verified
- Explicit consent scope (`ingest` vs `read`), expiry, and immediate revocation in CONNECT.
- Account deletion workflow (`DELETE /v1/users/me`) revokes active sessions and records retention-aware deletion requests.
