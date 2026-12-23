# ARTHA Deployment Foundation (Milestone 16)

## 1. Container & Compose Fixes

- Fixed `backend/Dockerfile` & `docker-compose.yml` build context so `intelligence/` is copied into `/app/intelligence` alongside `backend/app`, `alembic.ini`, and `alembic/`.
- Validated `docker-compose config -q` (`exit code 0`).
- Added `.env.example` documenting all required environment variables (`ARTHA_POSTGRES_PASSWORD`, `ARTHA_DATABASE_URL`, `ARTHA_REDIS_URL`, `ARTHA_JWT_SECRET_KEY`, `ARTHA_EVIDENCE_KEYS`, `ARTHA_INTEL_HMAC_KEYS`, `ARTHA_INTEL_AEAD_KEYS`).

## 2. Shared Rate Limiting & Observability

- Added `DistributedRateLimiter` in `backend/app/core/rate_limit.py` using Redis sorted sets (`artha:ratelimit:<key>`) when `ARTHA_REDIS_URL` is active, with automatic fallback to `SlidingWindowRateLimiter` when Redis is unavailable.
- `check_database_health()` uses `SELECT 1` and logs only exception class names without exposing DSNs or credentials.
