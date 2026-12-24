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

## 2. Authentication Methods & Status

| Method | Backend Endpoints | Frontend Flow | Status |
| :--- | :--- | :--- | :--- |
| **Email / Mobile + Password** | `POST /v1/auth/login`, `POST /v1/auth/refresh`, `POST /v1/auth/logout` | `/login` Password tab -> memory access token + `HttpOnly` refresh cookie -> reload restoration | **Verified** (Unit + Live E2E) |
| **Email OTP** | `POST /v1/auth/otp/email/request`, `POST /v1/auth/otp/email/verify` | `/login` Email OTP tab -> 6-digit `OtpVerification` -> `/setup` or dashboard | **Verified** (Backend unit/security tests + Frontend unit + Live E2E UI; requires `ARTHA_EMAIL_PROVIDER=webhook` in production) |
| **Mobile Number OTP** | `POST /v1/auth/otp/phone/request`, `POST /v1/auth/otp/phone/verify` | `/login` Mobile OTP tab -> 6-digit `OtpVerification` -> `/setup` or dashboard | **Verified** (Backend unit/security tests + Frontend unit + Live E2E UI; requires `ARTHA_SMS_PROVIDER=webhook` in production) |
| **Google OAuth / OIDC (PKCE)** | `GET /v1/auth/google/start`, `POST /v1/auth/google/callback` | `/login` Google button -> `/auth/google/callback` | **Verified with mocked OIDC & unconfigured `503` guard**; live Google sign-in awaits `ARTHA_GOOGLE_CLIENT_ID` / `ARTHA_GOOGLE_CLIENT_SECRET` |

---

## 3. Security Controls Verified

- **Password & Token Security:** Argon2id password hashing, HS256 short-lived JWT access tokens held strictly in React memory (never `localStorage`), `HttpOnly` + `SameSite=Lax` refresh cookies for browsers, and double-submit `X-CSRF-Token` validation.
- **No Client-Header Trust Boundary:** `X-ARTHA-Client` cannot downgrade browser responses to expose refresh tokens in JSON.
- **Refresh Lifecycle:** Single-use refresh-token rotation with reuse detection and token-family revocation, plus explicit server-side logout revocation.
- **Google OIDC Hardening:** Server-side PKCE verifier, single-use state consumption, `nonce` & ID token signature/claims validation, and cryptographically random `artha_oidc_bind` `HttpOnly` cookie hash check.
- **OTP Hardening:** Keyed HMAC-SHA256 OTP storage bound to normalized identifier, channel, and user intent (`purpose`), resend cooldown, max attempt lockout, and anti-enumeration neutral responses.
- **SSRF & Webhook Protection:** `WebhookOTPProvider` enforces exact hostname allowlisting, HTTPS-only, certificate verification, disabled redirects, and private/reserved IP rejection.
- **Rate Limiting:** `DistributedRateLimiter` backed by Redis in `production` (fails closed with `503` if Redis is unavailable).

---

## 4. Verification Results

All checks below were executed after the final code changes:

- **Backend Ruff (`backend\.venv\Scripts\ruff.exe check app ...`):** `All checks passed!`
- **Backend Pytest (`tests/test_phase1_final_verification.py`, `tests/test_phase1_multi_auth.py`, `tests/test_artha_guard.py`, `tests/test_enterprise_security.py`, `tests/test_security_assurance_m18.py`, `security/tests/test_security_engineering_suite.py`):** `33 passed, 2 skipped` (`test_live_redis_rate_limiter_if_available` and `test_live_postgres_otp_and_refresh_if_configured` skipped because Docker Desktop / live Redis & PostgreSQL 16 were not running).
- **Frontend Vitest (`apps/web`, `npm test`):** `8` test files passed, `21` tests passed.
- **Frontend ESLint (`apps/web`, `npm run lint`):** Passed with `0` errors.
- **Frontend Production Build (`apps/web`, `npm run build`):** `15/15` static routes compiled (`Next.js 16.5.3`).
- **Playwright Live E2E (`scripts\run_live_e2e.ps1`):** `4 passed` against FastAPI (`127.0.0.1:8000`) + Next.js (`127.0.0.1:3000`) with Alembic migrations `0001` through `0011_phase1_audit_hardening` applied to an isolated SQLite DB:
  - Unauthenticated redirect to `/login`
  - Customer RBAC restricted UI
  - Analyst console screenshots
  - Full analyst workflow including reload session restoration via `HttpOnly` refresh cookie + CSRF, explicit logout, unconfigured Google OIDC `503` handling, Mobile OTP UI, and Email OTP UI.

---

## 5. External Configuration Instructions (Production / Staging)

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

---

## 6. Remaining Blockers

1. **Docker Desktop / Live PostgreSQL 16 & Redis 7:** Docker Desktop daemon was not running in this environment, so live PostgreSQL 16 and Redis 7 integration tests (`test_live_redis_rate_limiter_if_available`, `test_live_postgres_otp_and_refresh_if_configured`) were skipped.
2. **Live External Credentials:** Real Google OAuth client credentials and SMS/Email gateway endpoints are not provisioned in the local environment; live third-party delivery remains unverified until configured.
