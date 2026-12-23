# ARTHA Mobile Analyst Application — Security Review

**Date:** 2026-12-23  
**Module:** `apps/mobile`

## 1. Verified Controls
- **Encrypted Token Storage**: Uses `flutter_secure_storage` (`EncryptedSharedPreferences` / Android Keystore) via `FlutterSecureStorageStore`; tokens are never stored in `SharedPreferences`.
- **Single-Flight Refresh Rotation**: `AuthController.refreshSession()` uses a `Completer<String?>` lock so concurrent `401` responses share a single `/v1/auth/refresh` call. Refresh failure clears storage and sets `sessionExpired = true`.
- **Backup Protection**: `android:allowBackup="false"` is set in `AndroidManifest.xml`.
- **Evidence Protection**: Internal/restricted evidence is locked (`Icons.lock_outline`) for `customer` roles in UI and enforced server-side. Downloaded evidence bytes are never cached to disk, and no evidence-delete or custody-edit endpoints are exposed.
- **Logging**: Credentials and tokens are never logged.

## 2. Remaining Mobile Hardening Items (Deferred)
- Android APK signing & Play Integrity / rooted-device attestation (requires Android SDK + release keystore).
- Certificate pinning with rotation/recovery strategy for production HTTPS endpoints.
- `FLAG_SECURE` screen-capture protection on sensitive evidence/report views.
