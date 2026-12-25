# ARTHA Model 1 — Scam Detection Engine: Repository Audit

**Status:** Audit & Planning Only (No Code Implemented)  
**Date:** 2026-12-25  
**Repository:** `D:\Artha\ARTHA-Platform`  

---

## 1. Executive Summary

The existing `ARTHA-Platform` modular monolith provides production-ready foundations for authentication, RBAC, object ownership, database connectivity, Alembic migrations, distributed rate limiting, structured redacting logging, standardized error envelopes, SSRF/DNS-rebinding guards, cryptographic primitives, and ML runtime dependencies. Model 1 (Scam Detection Engine) can be integrated cleanly as a new bounded module (`backend/app/modules/artha_scam_detection/`) without introducing a separate backend or duplicating core infrastructure.

---

## 2. Backend Structure & Entrypoint

- **Entrypoint:** `backend/app/main.py` (`create_app()`).
  - Configures lifespan logging (`configure_logging`), `SecurityHeadersMiddleware`, `CORSMiddleware`, `X-Correlation-ID` propagation middleware (`correlation_id_ctx`), `ops_metrics` counters, and `register_exception_handlers(app)`.
  - Mounts all module routers under `v1_router = APIRouter(prefix=settings.api_prefix)` where `api_prefix = "/v1"`.
  - Exposes `/v1/health`, `/v1/health/ready`, and role-gated `/v1/ops/metrics`.
- **Existing Modules (`backend/app/modules/`):**
  - `artha_guard` (`auth_router`, `users_router`)
  - `artha_connect` (`connections_router`, `consents_router`, `transactions_router`)
  - `artha_sentinel` (`risk_router`)
  - `artha_trace` (`trace_router`)
  - `artha_alert` (`alerts_router`, `notifications_router`, plus `domain/`, `ports/`, `application/`, `adapters/` hexagonal layers)
  - `artha_response` (`cases_router`)
  - `artha_intel` (`intel_router`)
- **Dependencies (`backend/pyproject.toml`):**
  - Web/API: `fastapi>=0.115.0`, `uvicorn[standard]>=0.30.0`, `pydantic>=2.9.0`, `pydantic-settings>=2.5.0`.
  - Persistence & Messaging: `sqlalchemy>=2.0.35`, `psycopg[binary]>=3.2.0`, `alembic>=1.13.0`, `redis>=5.1.0`, `aio-pika>=9.4.0`.
  - HTTP & Crypto: `httpx>=0.27.0`, `cryptography>=43.0.0`.
  - ML/Graph already installed: `scikit-learn>=1.5.0`, `numpy>=1.26.0`, `networkx>=3.3`.
  - Dev/QA: `pytest>=8.3.0`, `ruff>=0.6.0` (line-length 100, Python 3.11).

---

## 3. Authentication, Authorisation & Ownership

- **Implementation (`backend/app/modules/artha_guard/dependencies.py`):**
  - `get_current_user`: Validates Bearer JWT via `decode_access_token()`, loads active `User`, and attaches decoded claims to `request.state.auth_claims`.
  - `require_roles(*allowed_roles)`: Enforces RBAC and mandatory MFA (`mfa_enrollment_required` / `mfa_verified`) for privileged roles (`analyst`, `admin`).
  - `require_fresh_auth`: Step-up authentication check for sensitive operations.
  - `enforce_ownership(owner_id, current_user, allow_roles=...)`: Enforces strict per-user object ownership with explicit role exceptions.
- **Audit Persistence (`backend/app/modules/artha_guard/audit.py`):**
  - `record_audit_event(db, actor_id=..., action=..., resource_type=..., resource_id=..., metadata=...)` persists `AuditEvent` rows with `correlation_id_ctx`.

---

## 4. Database, Migrations & Redis

- **Database Engine (`backend/app/core/database.py`):**
  - `create_db_engine()`, `SessionLocal`, `get_db()`, `check_database_health()`.
  - PostgreSQL 16 (`psycopg`) in runtime/Docker; SQLite supported in `pytest` via `connect_args={"check_same_thread": False}`.
- **ORM Models (`backend/app/models/base.py`, exported via `backend/app/models/__init__.py`):**
  - Uses SQLAlchemy 2.0 `Base` declarative models with `Uuid`, `JSON().with_variant(postgresql.JSONB(...), "postgresql")`, and timezone-aware timestamps.
- **Alembic Migrations (`backend/alembic/versions/`):**
  - Latest migration head: `0014_outbox_and_idempotency` (`0014_transactional_outbox_and_idempotency.py`, revising `0013_refresh_token_assurance`).
  - Any new Model 1 tables must chain cleanly from `0014_outbox_and_idempotency`.
- **Redis & Rate Limiting (`backend/app/core/rate_limit.py`):**
  - `DistributedRateLimiter` provides Redis sorted-set sliding-window limiting (`artha:ratelimit:{key}`) with fail-closed `503` in `staging`/`production` when Redis is unavailable and `SlidingWindowRateLimiter` in-memory fallback in `development`/`test`.

---

## 5. Logging, Error Handling & Configuration

- **Configuration (`backend/app/core/config.py`):**
  - `Settings(BaseSettings)` with `env_prefix="ARTHA_"`, `SecretStr` for secrets, and `@model_validator` production checks.
  - Automatically skips `.env` when `PYTEST_CURRENT_TEST` or `ARTHA_ENV=test` is set.
- **Error Envelope (`backend/app/core/errors.py`):**
  - `ArthaError(code, message, status_code)` returns `{ "error": { "code", "message", "correlation_id" } }`.
  - Global handlers catch `ArthaError`, `RequestValidationError` (`422 VALIDATION_ERROR`), and unhandled exceptions (`500 INTERNAL_ERROR`) without leaking internals.
- **Logging (`backend/app/core/logging.py`):**
  - `RedactingJsonFormatter` and `RedactingPlainFormatter` call `redact_sensitive_text()` to mask Bearer tokens, passwords/OTPs/secrets, and 9–18 digit numeric account-like sequences.

---

## 6. Security Controls & Threat-Intel Primitives Already Present

- **SSRF & DNS Rebinding (`backend/app/modules/artha_intel/provider.py`):**
  - `validate_outbound_endpoint(endpoint_url, allowed_hosts=..., resolver=...)` enforces `https`, explicit hostname allowlisting, and DNS resolution checks rejecting private, loopback, link-local, multicast, reserved, and unspecified IPs (`_is_disallowed_ip`).
  - `ProviderConfig` and `ProviderHealthState` manage timeouts, byte limits, per-minute rate limits, retries, and health status.
- **Sensitive Data Protection (`backend/app/modules/artha_intel/crypto.py`, `provider_helpers.py`):**
  - Keyed HMAC-SHA256 fingerprinting and AES-256-GCM (`AEAD1:`) keyring management (`get_intel_keyring()`), plus `mask_sensitive_indicator()`.

---

## 7. Frontend & Mobile API Integration

- **Web (`apps/web/src/lib/api.ts`):**
  - `apiRequest<T>(path, opts)` targets `NEXT_PUBLIC_ARTHA_API_URL` (default `http://127.0.0.1:8001/v1`), attaches `Authorization: Bearer ...`, `X-CSRF-Token` for state-changing requests, `credentials: "include"`, and parses `ArthaError` envelopes into `ApiError`.
- **Mobile (`apps/mobile/lib/core/api_client.dart`):**
  - `ArthaApiClient.request(path, method, token, body)` targets `ARTHA_API_URL` (default `http://10.0.2.2:8001/v1`), attaches `X-Correlation-ID`, `Authorization: Bearer ...`, handles `401` single-flight refresh, and surfaces `ApiException`.

---

## 8. Test Conventions & Fixtures

- **Backend Fixtures (`tests/conftest.py`):**
  - `test_engine` creates a per-test SQLite database from `Base.metadata`.
  - `client` overrides `ARTHA_ENV=test`, `ARTHA_REDIS_URL=""`, `db_module.engine`, and `db_module.SessionLocal`, yielding a `FastAPI` `TestClient`.

---

## 9. Integration Points Summary (Zero Duplication)

| Concern | Existing ARTHA Component to Reuse | Model 1 Usage |
| :--- | :--- | :--- |
| Routing & Versioning | `v1_router` in `backend/app/main.py` | Mount `scam_detection_router` (`/v1/scam-detection`) |
| Auth, RBAC, Ownership | `get_current_user`, `require_roles`, `enforce_ownership` | Authenticate callers; isolate scan history by `user_id` |
| Database & Migrations | `get_db`, `Base`, Alembic `0014` head | Add ORM models & `0015_artha_scam_detection` |
| Rate Limiting | `DistributedRateLimiter` | Instantiate `scam_scan_rate_limiter` per user/IP |
| Error Handling | `ArthaError` & global handlers | Raise `ArthaError` for validation/SSRF/quota errors |
| Logging & Audit | `artha.*` loggers & `record_audit_event` | Redact sensitive text; audit scan/feedback events |
| Outbound Provider Guards | `validate_outbound_endpoint`, `ProviderConfig` | Reuse for threat-intel lookups; never fetch raw user URLs |
| Configuration | `Settings` in `backend/app/core/config.py` | Add `ARTHA_SCAM_*` typed settings |
