# ARTHA Module Validation Matrix

| Module | Implemented APIs | Primary Controls | Validation Scope in Milestone 13 |
|---|---|---|---|
| **GUARD** | `/v1/auth/*`, `/v1/users/me`, `/v1/ops/metrics` | Argon2id, JWT, refresh rotation, RBAC, rate limit | Auth, cross-user denial, RBAC, audit completeness |
| **CONNECT** | `/v1/connections`, `/v1/consents`, `/v1/transactions/*` | Scoped consent, CSV validation, dedup fingerprint | 5 pilot CSV imports, revoked/read-only consent, duplicate rejection |
| **SENTINEL** | `/v1/risk/*` | 10 deterministic rules + Isolation Forest | Precision/Recall/F1 across Scenarios A–E (synthetic) |
| **TRACE** | `/v1/trace/*` | Bounded multi-hop graph, confirmed vs inferred | Forward/backward paths, cycles, shared counterparties, hop bounds |
| **ALERT** | `/v1/alerts/*`, `/v1/notifications/*` | Correlation, CAS transitions, escalation | Correlation, duplicate ingestion, invalid transitions |
| **RESPONSE** | `/v1/cases/*` | AES-256-GCM vault, SHA-256, append-only custody | Case lifecycle, tamper detection, key rotation, 1930 report |
| **INTEL** | `/v1/intel/*` | 12 patterns, deduplicated exposure, analyst review | Pattern detection & lead prioritization |
| **Web / Mobile** | `apps/web`, `apps/mobile` | In-memory / `FlutterSecureStorage` auth | Playwright live E2E + contract compatibility audit |
