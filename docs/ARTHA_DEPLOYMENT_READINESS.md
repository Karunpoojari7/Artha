# ARTHA Deployment Readiness Assessment

**Date:** 2026-12-23  
**Overall Verdict:** **Development-Verified (SQLite + Live Web Console); Staging/Production Deployment Blocked Pending PostgreSQL Verification**

## 1. Configuration Separation (Dev / Staging / Production)
| Setting | Development | Staging | Production |
|---|---|---|---|
| `ARTHA_ENV` | `development` | `staging` | `production` |
| `ARTHA_JWT_SECRET_KEY` | Local dev placeholder allowed | >=32 chars non-default (enforced by Pydantic) | >=32 chars KMS/vault secret (enforced by Pydantic) |
| `ARTHA_DATABASE_URL` | `postgresql+psycopg://...@localhost:5432/artha_db` | Managed PostgreSQL TLS (`sslmode=require`) | Managed PostgreSQL TLS + least-privilege role |
| `ARTHA_CORS_ORIGINS` | `http://localhost:3000` | Explicit staging origin | Explicit production HTTPS origin only |
| `ARTHA_LOG_JSON` | `true` | `true` | `true` (with PII/token redaction) |

## 2. Operational Controls Verified
- **Health & Readiness**: `GET /v1/health` (liveness) and `GET /v1/health/ready` (DB readiness without credential/DSN exposure).
- **Structured Logging & Correlation**: JSON logs with `X-Correlation-ID` propagation and sensitive-field redaction.
- **Auth Lifecycle**: In-memory access + refresh tokens in `apps/web` with single-flight `refreshAccessToken()` coalescing on `401` to avoid refresh-token reuse lockouts during concurrent requests.
- **Security Headers & Non-Root Container**: `backend/Dockerfile` runs as non-root user; CORS restricted to explicit origins.

## 3. Remaining Gaps Before Production
1. **PostgreSQL 16 Verification**: Pending Docker Desktop startup on host (`ARTHA_POSTGRESQL_VERIFICATION.md`).
2. **Database Connection Pooling**: Tune `pool_size` and `max_overflow` in `create_db_engine()` for production worker concurrency.
3. **Evidence Storage**: Migrate local `.artha_evidence/` to encrypted object storage (S3/MinIO with SSE-KMS) for multi-replica deployments.
4. **HttpOnly Cookie Session Option**: Current SPA keeps refresh tokens in React memory (cleared on page reload); evaluate BFF/HttpOnly-cookie refresh proxy for multi-tab persistence in production.
