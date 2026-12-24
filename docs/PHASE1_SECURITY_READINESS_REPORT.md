# ARTHA Phase 1 — Second-Pass Security & Quality Audit Report

**Baseline Commit Audited:** `1fd237e`  
**Audit Scope:** `artha_guard` (OTP, Google OIDC PKCE, Sessions, Rate Limiting, Providers, Audit), Migrations `0010`–`0011`, Web Console (`apps/web`), and Environment Configuration.

> [!IMPORTANT]
> This report documents local automated verification on SQLite and controlled mock providers. **Live PostgreSQL 16, live Redis, external Google OIDC credentials, and live SMS/Email vendor delivery remain unverified on this host.**

---

## 1. Security Audit Findings & Fixed Issues

| ID | Severity | Finding in `1fd237e` | Fix Implemented |
| --- | --- | --- | --- |
| `P1-01` | **High** | `ARTHA_OTP_HMAC_SECRET` was not validated in `Settings.validate_production_security()` | Enforced non-default `>=32`-char `ARTHA_OTP_HMAC_SECRET` in `staging`/`production` (`backend/app/core/config.py`) |
| `P1-02` | **High** | OTP consumption lacked atomic conditional DB update and lacked `purpose` binding | Added `purpose` (`login`/`register`/`recovery`/`identity_change`) to `OtpChallenge` + HMAC input + atomic `UPDATE ... WHERE consumed_at IS NULL AND invalidated_at IS NULL` (`otp_service.py`, `0011_phase1_audit_hardening.py`) |
| `P1-03` | **High** | `DistributedRateLimiter` silently fell back to in-memory limiting in `staging`/`production` if Redis failed; `/google/start` & `/google/callback` lacked rate limiting | Fail-closed (`503 RATE_LIMITER_UNAVAILABLE`) in `staging`/`production` when Redis is unavailable unless explicitly overridden; added `auth_rate_limiter.check` to `/google/start` & `/google/callback` (`rate_limit.py`, `router.py`) |
| `P1-04` | **High** | `WebhookOTPProvider` only checked `https://` without host allowlist or private/reserved IP DNS blocking | Added `validate_webhook_url` enforcing HTTPS, `ARTHA_OTP_WEBHOOK_ALLOWED_HOSTS`, non-redirecting `httpx.post`, and private/loopback/link-local/reserved IP rejection (`providers.py`) |
| `P1-05` | **Medium** | Refresh tokens lacked `HttpOnly` cookie + CSRF double-submit flow | Added `artha_refresh_token` (`HttpOnly`, `SameSite=Lax`, `Secure` in staging/prod, `path=/v1/auth`) + `artha_csrf_token` (`X-CSRF-Token` validation) alongside JSON body compatibility (`router.py`, `apps/web/src/lib/api.ts`) |
| `P1-06` | **Medium** | `OidcState` lacked browser binding; disabled-account login & failed OTP/OIDC lacked uniform audit events | Added `browser_binding_hash` on `OidcState` (`0011_phase1_audit_hardening.py`, `google_oidc.py`) and `AuditEvent` logging for failed login, failed OTP, and failed OIDC |

---

## 2. Remaining Issues & Host Blockers

1. **PostgreSQL 16 & Redis Live Verification (`Host Blocker`):** `com.docker.service` is stopped and no local PostgreSQL/Redis service is installed on the host. Migrations `0010`–`0011` and multi-worker Redis rate limiting have **not** yet been executed against live PostgreSQL 16 or live Redis.
2. **External Provider Credentials:** Live Google OIDC, SMS webhook, and Email webhook delivery have **not** been tested against real vendor endpoints.
3. **Licensed `Ancola` Font:** Pending placement of `Ancola.woff2` in `apps/web/public/fonts/`; `.font-display` uses a geometric fallback.

---

## 3. Migration Status

- **`0010_phase1_multi_auth`:** Adds `users` verification/onboarding/terms columns + `external_identities`, `otp_challenges`, `oidc_states`, `user_auth_consents`.
- **`0011_phase1_audit_hardening`:** Adds `otp_challenges.purpose` and `oidc_states.browser_binding_hash`.
- **Verified:** Clean `0001` -> `0011` upgrade on SQLite. PostgreSQL 16 execution pending Docker Desktop startup.

---

## 4. Test Results

| Suite | Command | Result |
| --- | --- | --- |
| **Backend Ruff** | `.\backend\.venv\Scripts\ruff.exe check backend/app tests/test_phase1_multi_auth.py backend/alembic/versions/0011_phase1_audit_hardening.py` | **All checks passed** |
| **Backend Pytest** | `.\backend\.venv\Scripts\pytest.exe tests/test_phase1_multi_auth.py tests/test_artha_guard.py security/tests/test_security_engineering_suite.py -q` | **22 passed, 0 failed** (SQLite) |
| **Frontend Vitest** | `npm test` (in `apps/web`) | **8 files, 20 passed, 0 failed** |
| **Frontend ESLint** | `npm run lint` (in `apps/web`) | **0 errors, 0 warnings** |
| **Next.js Build** | `npm run build` (in `apps/web`) | **Passed** (`15/15` static routes) |
| **Playwright E2E** | `.\scripts\run_live_e2e.ps1` | **4 passed, 0 failed** (SQLite + FastAPI + Next.js) |
