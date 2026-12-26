# ARTHA Android WebAuthn / Passkey Verification Report

**Date:** 2026-12-26

---

## 1. Audited Components & Security Controls
- **Backend WebAuthn (`backend/app/modules/artha_guard/webauthn_service.py`):**
  - Registration & authentication challenges stored in Redis with TTL (`webauthn_challenge_ttl_seconds=300`) and consumed atomically via `GETDEL` (`WebAuthnChallengeStore.consume`), failing closed (`503 CHALLENGE_STORE_UNAVAILABLE`) in production when Redis is unavailable.
  - Verifies `expected_rp_id`, `expected_origin`, `expected_challenge`, cryptographic signature, `require_user_verification=True`, credential ownership (`user_id`), credential ID uniqueness, and monotonic/zero signature-counter semantics (`WEBAUTHN_CLONED_CREDENTIAL` on regression).
  - Anti-enumeration: authentication options return a deterministic synthetic `allow_credentials` descriptor when an unknown identifier is supplied.
- **Flutter Bridge (`apps/mobile/lib/core/passkey_bridge.dart`):**
  - Uses `package:passkeys` (`PasskeyAuthenticator`), mapping `NoCredentialsAvailableException`, `DomainNotAssociatedException`, `PasskeyAuthCancelledException`, and platform-unsupported errors to user-safe `PasskeyBridgeException` messages.
- **Digital Asset Links (`backend/app/main.py`):**
  - `GET /.well-known/assetlinks.json` returns `200 OK` (`[]` when unconfigured, valid Google Digital Asset Links manifest when `ARTHA_ANDROID_SHA256_FINGERPRINTS` is configured).

## 2. Automated & Live Verification Results
- **Live Redis Challenge Single-Use (`docker compose exec -T backend python ...`):**
  - `CHALLENGE_SINGLE_USE: True` (first consume succeeded, second consume returned `None`).
  - Current runtime config: `RP_ID=localhost`, `ORIGINS=['http://localhost:3000', 'http://127.0.0.1:3000']`.
- **Web Tests (`apps/web`):** `stage4_passkey_mfa_settings.test.tsx` & `auth.test.tsx` passed.
- **Mobile Tests (`apps/mobile`):** `passkey_mfa_security_test.dart` passed (**6/6 tests**).
- **Added Test Coverage (`tests/test_webauthn_passkeys.py`):** Added `test_android_assetlinks_and_apk_key_hash_origin` verifying empty vs configured `/.well-known/assetlinks.json` output (not runnable directly on Windows host because `psycopg` is only installed in the Docker container).

## 3. Unresolved External Setup Requirements (Why Physical Android Passkeys Cannot Complete Over `localhost` USB)
1. **No Public HTTPS Domain Configured:** `ARTHA_WEBAUTHN_RP_ID` is currently `localhost` (`http://127.0.0.1:8001/v1`). Google Play Services / Android Credential Manager requires a publicly reachable HTTPS domain serving `/.well-known/assetlinks.json`.
2. **No Release Signing Keystore:** `build.gradle.kts` uses the debug signing config for release builds. A production release keystore and its SHA-256 fingerprint must be generated before Play Store / external release.
3. **Device Enrollment:** No passkey is currently enrolled on the test device for an ARTHA account; once an HTTPS domain + `assetlinks.json` + `android:apk-key-hash:pPO5mb_Br85vnG3WFebnDFPBt5A28gbSUvD7QGCxyNU` are active, sign in via Email OTP/Password/Google and register a passkey in Security Settings.
