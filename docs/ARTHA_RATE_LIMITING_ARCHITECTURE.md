# ARTHA Rate-Limiting Architecture

**Date:** 2026-12-23  
**Current Implementation:** `backend/app/core/rate_limit.py` (`SlidingWindowRateLimiter`)

## 1. Multi-Worker & Restart Behavior
- **Current State (Single-Process In-Memory)**: `SlidingWindowRateLimiter` uses a `threading.Lock` and per-process `deque` dictionary. It is thread-safe within one Uvicorn worker, **but** state is not shared across multiple Gunicorn/Uvicorn workers, multiple container replicas, or process restarts.
- **Scope**: Explicitly documented for single-process development/demo use only; distributed rate limiting is **not** claimed.

## 2. Production / Multi-Worker Design (Redis)
- `docker-compose.yml` already provisions `redis:7-alpine`.
- For multi-worker pilot/production:
  - Implement `RedisSlidingWindowRateLimiter` using atomic Redis Lua script (`ZREMRANGEBYSCORE` + `ZCARD` + `ZADD` + `EXPIRE`) keyed by `rl:login:{client_ip}:{identifier_hash}`.
  - Fallback behavior on Redis unavailability: fail-closed on `/v1/auth/login` or edge-gateway rate limiting at Nginx/Envoy/WAF.
