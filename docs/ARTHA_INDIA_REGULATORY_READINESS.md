# ARTHA India Regulatory Readiness Assessment (Milestone 18)

*Technical readiness assessment only — does not constitute legal advice or regulatory certification.*

| Framework | Relevant Control | Current Implementation | Gap / Owner |
| --- | --- | --- | --- |
| **DPDP Act, 2023** | Purpose-limited consent, erasure/correction, breach/audit logs | CONNECT consent scopes/revocation, `PATCH/DELETE /v1/users/me`, `AuditEvent` | Formal DPO governance & retention automation (Legal/Ops) |
| **RBI Cyber Security / AA** | Access control, encryption at rest, tamper-evident logs | Argon2id, RBAC, `AES-256-GCM`, `HMAC-SHA256`, structured logs | Live PostgreSQL 16 + KMS + external SIEM (Infra/SecOps) |
| **CERT-In Directions, 2022** | 180-day log retention, UTC timestamps, incident response | UTC ISO-8601 `AuditEvent`s, RESPONSE case & incident workflows | Centralized 180-day immutable log sink & NTP audit (SecOps) |
