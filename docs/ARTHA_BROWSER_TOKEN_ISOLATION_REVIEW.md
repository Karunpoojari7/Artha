# ARTHA Browser vs. Native-Mobile Token Isolation Review

**Baseline Audited:** `0ff5e42`  
**Scope:** `backend/app/modules/artha_guard/router.py`, `schemas.py`, `google_oidc.py`, `providers.py`, `apps/web/src/lib/api.ts`, `apps/web/src/lib/auth-context.tsx`, `apps/mobile/lib/core/auth_controller.dart`

---

## 1. Finding Resolved — Client Header Trust (`X-ARTHA-Client`)

- **Previous Risk:** `router.py` inspected `X-ARTHA-Client: browser` to decide whether to omit `refresh_token` from JSON. An attacker or XSS payload omitting, modifying, or forging `X-ARTHA-Client: mobile` on browser auth routes could cause `refresh_token` to be returned in JSON.
- **Correction Implemented:**
  - Removed `_is_browser_client` and `X-ARTHA-Client` header trust from both `router.py` and `apps/web/src/lib/api.ts`.
  - **Browser Authentication Endpoints (`/v1/auth/login`, `/v1/auth/refresh`, `/v1/auth/logout`, `/v1/auth/otp/email/verify`, `/v1/auth/otp/phone/verify`, `/v1/auth/google/callback`):**
    - Return `BrowserTokenResponse` (`access_token`, `token_type`, `expires_in` — **no `refresh_token` field**).
    - Always set `artha_refresh_token` (`HttpOnly`, `SameSite=Lax`, `Secure` in staging/prod, `path=/v1/auth`) and `artha_csrf_token`.
    - `/v1/auth/refresh` and `/v1/auth/logout` exclusively read the `HttpOnly` `artha_refresh_token` cookie and validate `X-CSRF-Token` == `artha_csrf_token`.
  - **Separate Native Mobile Authentication Contract (`/v1/auth/mobile/*`):**
    - `/v1/auth/mobile/login`, `/v1/auth/mobile/refresh`, `/v1/auth/mobile/logout`, `/v1/auth/mobile/otp/email/verify`, `/v1/auth/mobile/otp/phone/verify` return `TokenResponse` (with `refresh_token` in JSON, no browser cookies).
    - `apps/mobile/lib/core/auth_controller.dart` updated to `/auth/mobile/login`, `/auth/mobile/refresh`, `/auth/mobile/logout` using `SecureTokenStore` (Android platform-backed `flutter_secure_storage`).

## 2. Additional Security Checks Verified

- **Google OIDC Atomic State Consumption (`google_oidc.py`):** Replaced in-memory `consumed_at` mutation with an atomic SQL `UPDATE ... WHERE state = :state AND consumed_at IS NULL AND expires_at > :now` (`synchronize_session=False`, `rowcount == 1`).
- **Webhook TLS Hostname Validation (`providers.py`):** `WebhookOTPProvider` pins `httpx.post` to the validated resolved IP (`https://<ip>:<port><path>`) with `Host: <host>`, `extensions={"sni_hostname": <host>}`, `verify=True`, `follow_redirects=False`, and non-empty `ARTHA_OTP_WEBHOOK_ALLOWED_HOSTS`.

## 3. Automated Test Coverage

- `tests/test_phase1_final_verification.py::test_browser_client_hides_refresh_token_in_json` verifies:
  - Browser login without `X-ARTHA-Client`, with forged `X-ARTHA-Client: mobile`, and with modified `X-ARTHA-Client: native-app` never exposes `refresh_token` in JSON.
  - Browser refresh without `X-ARTHA-Client` and with wrong `X-ARTHA-Client: mobile` rotates the `HttpOnly` cookie and never exposes `refresh_token` in JSON.
  - Browser logout clears cookies and revokes the session.
  - Native `/v1/auth/mobile/*` returns `refresh_token` in JSON and enforces rotation + `TOKEN_REUSE_DETECTED`.
