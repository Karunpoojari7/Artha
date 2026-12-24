# ARTHA Authentication Implementation & Verification Report

**Date:** 2026-12-24  
**Scope:** Multi-method authentication across FastAPI (`backend/app/modules/artha_guard`) and Next.js (`apps/web`), session restoration, error handling, and security controls.

---

## 1. Root Causes Identified & Fixed

1. **Production Mock OTP Provider Error Handling (`backend/app/modules/artha_guard/providers.py`, commit `5bba32b`)**
   - In `staging` and `production`, leaving `ARTHA_SMS_PROVIDER=mock` or `ARTHA_EMAIL_PROVIDER=mock` previously fell through to `DevMockSMSProvider` / `DevMockEmailProvider`, raising an unhandled `RuntimeError` (`500`).
   - Fixed `get_sms_provider()` and `get_email_provider()` to raise `ArthaError(code="PROVIDER_NOT_CONFIGURED", status_code=503)` with safe messages (`"SMS delivery is unavailable."` / `"Email delivery is unavailable."`).

2. **Browser Session Restoration Across SSR & Page Reload (`apps/web/src/lib/auth-context.tsx`, `apps/web/src/components/AppShell.tsx`)**
   - `isRestoring` previously initialized using `typeof document !== "undefined" && document.cookie.includes("artha_csrf_token=")`, which evaluated to `false` during Next.js SSR and initial hydration, causing `AppShell` to redirect authenticated users to `/login` before client-side refresh could run.
   - Fixed by initializing `isRestoring = true`, waiting for `!isRestoring` in `AppShell`, and running a mount effect that checks for `artha_csrf_token=` before calling `POST /v1/auth/refresh` (with `credentials: "include"` + `X-CSRF-Token`) and `GET /v1/users/me`.

3. **Same-Site Cookie Domain Consistency (`apps/web/src/lib/api.ts`)**
   - `API_BASE_URL` defaulted to `http://localhost:8000/v1` even when the Next.js app was served from `http://127.0.0.1:3000`. Because `127.0.0.1` and `localhost` are distinct cookie hosts, `artha_csrf_token` and the `HttpOnly` refresh cookie were not shared on `127.0.0.1` reloads.
   - Added `resolveApiBaseUrl()` so when `NEXT_PUBLIC_ARTHA_API_URL` is unset and `window.location.hostname === "127.0.0.1"`, requests target `http://127.0.0.1:8000/v1`.

4. **Safe User-Facing Error Mapping (`apps/web/src/lib/auth-errors.ts`, `apps/web/src/app/login/page.tsx`, `apps/web/src/components/OtpVerification.tsx`)**
   - Mapped backend `ApiError.code` values (`GOOGLE_OIDC_NOT_CONFIGURED`, `PROVIDER_NOT_CONFIGURED`, `OTP_DELIVERY_FAILED`, `INVALID_OTP`, `OTP_EXPIRED`, `OTP_MAX_ATTEMPTS`, `OTP_RESEND_COOLDOWN`, `RATE_LIMIT_EXCEEDED`, `INVALID_CREDENTIALS`, `ACCOUNT_INACTIVE`, `ACCOUNT_DISABLED`, `INVALID_EMAIL`, `INVALID_PHONE`, `RATE_LIMITER_UNAVAILABLE`) and `5xx`/network errors to clean user-facing messages without exposing raw stack traces or secrets.

---

## 2. Authentication Methods & Operational Status

| Method | Backend Endpoints | Verification Scope | Operational Status |
| :--- | :--- | :--- | :--- |
| **Email / Mobile + Password** | `POST /v1/auth/login`, `POST /v1/auth/refresh`, `POST /v1/auth/logout` | Backend Pytest + Frontend Vitest + Live Playwright E2E (SQLite) | **Verified** locally; PG16/Redis 7 live check blocked (Docker engine unavailable) |
| **Email OTP** | `POST /v1/auth/otp/email/request`, `POST /v1/auth/otp/email/verify` | Backend Pytest (dev mock adapter, expiry, atomic consumption, rate limit, prod `503`) + Vitest + E2E UI | **Verified with dev mock adapter**; real email delivery **NOT VERIFIED** (requires webhook/SMTP credentials) |
| **Mobile Number OTP** | `POST /v1/auth/otp/phone/request`, `POST /v1/auth/otp/phone/verify` | Backend Pytest (phone normalization, dev mock adapter, expiry, rate limit, prod `503`) + Vitest + E2E UI | **Verified with dev mock adapter**; real SMS delivery **NOT VERIFIED** (requires webhook/SMS credentials) |
| **Google OAuth / OIDC (PKCE)** | `GET /v1/auth/google/start`, `POST /v1/auth/google/callback` | Backend Pytest (PKCE, state, nonce, `artha_oidc_bind` cookie, mocked RSA ID token, `503` unconfigured) + E2E UI | **Verified with mocked OIDC & unconfigured `503` guard**; real Google sign-in **NOT VERIFIED** (credentials not configured) |

---

## 3. Verification Matrix (By Test Layer)

### A. Unit Tests
- **Backend Ruff (`backend\.venv\Scripts\ruff.exe check app ...`):** `All checks passed!`
- **Frontend Vitest (`apps/web`, `npm test`):** `8` test files passed, `21` tests passed.
- **Frontend ESLint (`apps/web`, `npm run lint`):** Passed with `0` errors.
- **Frontend Production Build (`apps/web`, `npm run build`):** `15/15` static routes compiled (`Next.js 16.5.3`).

### B. Integration Tests (Backend Pytest — FastAPI TestClient + SQLite)
- **Command:** `.\backend\.venv\Scripts\pytest.exe tests/test_phase1_final_verification.py tests/test_phase1_multi_auth.py tests/test_artha_guard.py tests/test_enterprise_security.py tests/test_security_assurance_m18.py security/tests/test_security_engineering_suite.py -q`
- **Result:** **`33 passed, 2 skipped`**
- **Skipped Tests & Reasons:**
  1. `test_live_redis_rate_limiter_if_available` — **SKIPPED**: `Live Redis not reachable on localhost:6379` (Docker Desktop daemon pipe `npipe:////./pipe/dockerDesktopLinuxEngine` unavailable; `com.docker.service` stopped).
  2. `test_live_postgres_otp_and_refresh_if_configured` — **SKIPPED**: `ARTHA_LIVE_PG_URL not set` (PostgreSQL 16 container not running because Docker Desktop engine could not start without elevated service start).

### C. Browser E2E Tests (Playwright against Live FastAPI + Next.js)
- **Command:** `.\scripts\run_live_e2e.ps1` (Alembic migrations `0001`–`0011_phase1_audit_hardening` applied to isolated SQLite DB; FastAPI `:8000` + Next.js `:3000`).
- **Result:** **`4 passed`** (`13.0s`):
  - Unauthenticated redirect to `/login`
  - Customer RBAC restricted UI
  - Analyst console screenshots
  - Full analyst workflow: login -> CONNECT -> Transactions -> SENTINEL -> TRACE -> Alerts -> Cases -> INTEL -> **`page.reload()` session restoration via `HttpOnly` refresh cookie + `X-CSRF-Token`** -> explicit logout -> unconfigured Google OIDC `503` -> Mobile OTP UI -> Email OTP UI.

### D. Real External-Provider & Infrastructure Tests
- **PostgreSQL 16 & Redis 7 Live Verification:** **BLOCKED** in this session (`dockerDesktopLinuxEngine` pipe unavailable, `com.docker.service` stopped, no local PostgreSQL/Redis services installed).
- **Google OAuth / SMS / Email Live Delivery:** **NOT RUN** (no live third-party credentials provisioned in `.env`).

---

## 4. External Configuration Instructions (Production / Staging)

### A. Google Cloud Console (OAuth 2.0 / OIDC)
1. In Google Cloud Console -> **APIs & Services -> Credentials**, create an **OAuth 2.0 Client ID** (Web application).
2. Add authorized JavaScript origins (e.g., `http://localhost:3000`, `https://app.artha.example`).
3. Add authorized redirect URIs matching `ARTHA_GOOGLE_REDIRECT_URIS` (e.g., `http://localhost:3000/auth/google/callback`).
4. Set backend environment variables (never commit secrets):
   - `ARTHA_GOOGLE_CLIENT_ID=<client-id>`
   - `ARTHA_GOOGLE_CLIENT_SECRET=<client-secret>`
   - `ARTHA_GOOGLE_REDIRECT_URIS=http://localhost:3000/auth/google/callback`

### B. SMS & Email OTP Providers
For `staging` or `production`, configure HTTPS webhook delivery instead of `mock`:
- `ARTHA_SMS_PROVIDER=webhook`
- `ARTHA_SMS_WEBHOOK_URL=https://<allowlisted-sms-gateway>/send`
- `ARTHA_EMAIL_PROVIDER=webhook`
- `ARTHA_EMAIL_WEBHOOK_URL=https://<allowlisted-email-gateway>/send`
- `ARTHA_WEBHOOK_ALLOWLIST=<exact-comma-separated-hostnames>`
- `ARTHA_WEBHOOK_AUTH_TOKEN=<bearer-token>`

### C. Database & Redis
- `ARTHA_DATABASE_URL=postgresql+psycopg://...`
- `ARTHA_REDIS_URL=redis://...`
