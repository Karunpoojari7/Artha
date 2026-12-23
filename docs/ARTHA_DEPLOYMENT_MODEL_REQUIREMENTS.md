# ARTHA Deployment Model Requirements Matrix

| Requirement | A. Isolated Synthetic Demo | B. Single-Institution Pilot | C. Multi-Org / Multi-Bank | D. Production |
|---|---|---|---|---|
| **In-Memory Rate Limiter** | Sufficient (single process) | Sufficient only if 1 worker | Replace with Redis Lua | **Mandatory**: Redis + WAF |
| **Redis Shared Rate Limiter** | Optional | Recommended | **Mandatory** | **Mandatory** |
| **ADR-012 Multi-Tenancy & RLS** | Not required (user-scoped) | Optional (single org) | **Mandatory** | **Mandatory** |
| **Evidence Encryption** | Local `ARTHAENC1` AEAD | Local AEAD + Key Rotation | Managed KMS + Tenant KEKs | **Mandatory**: KMS + WORM |
| **PostgreSQL 16 + `pg_dump`** | SQLite acceptable for demo | **Mandatory**: PG 16 + TLS | **Mandatory**: PG 16 + RLS | **Mandatory**: Managed HA PG |
| **Operational Monitoring** | JSON logs + `/v1/ops/metrics` | Centralized SIEM + alerts | Per-tenant audit isolation | **Mandatory**: 24x7 SOC/SIEM |
