# ARTHA Android WebAuthn / Passkey Setup Guide

**Date:** 2026-12-26  
**Android Application ID:** `in.artha.mobile.artha_mobile` (`apps/mobile/android/app/build.gradle.kts`)  
**Flutter Bridge:** `apps/mobile/lib/core/passkey_bridge.dart` (`package:passkeys`)  
**Backend WebAuthn Service:** `backend/app/modules/artha_guard/webauthn_service.py`

---

## 1. Signing Certificate Fingerprints

### Debug Keystore (Local Development Only)
Extracted from `%USERPROFILE%\.android\debug.keystore` (`alias: androiddebugkey`):
- **SHA-256 Fingerprint:**  
  `A4:F3:B9:99:BF:C1:AF:CE:6F:9C:6D:D6:15:E6:E7:0C:53:C1:B7:90:36:F2:06:D2:52:F0:FB:40:60:B1:C8:D5`
- **Derived WebAuthn Android Origin:**  
  `android:apk-key-hash:pPO5mb_Br85vnG3WFebnDFPBt5A28gbSUvD7QGCxyNU`

> **WARNING:** Never publish or deploy the debug certificate fingerprint for production/release builds.

### Release Keystore (External Setup Required)
`apps/mobile/android/app/build.gradle.kts` currently sets `signingConfig = signingConfigs.getByName("debug")` in `buildTypes.release`. Before releasing:
1. Generate a dedicated release keystore outside Git.
2. Extract its public SHA-256 fingerprint via `keytool -list -v -keystore <release.jks>`.
3. Derive its `android:apk-key-hash:<base64url(sha256_bytes)>` and configure `ARTHA_ANDROID_SHA256_FINGERPRINTS` + `ARTHA_WEBAUTHN_ORIGINS`.

---

## 2. Digital Asset Links (`/.well-known/assetlinks.json`)

The FastAPI backend serves `GET /.well-known/assetlinks.json` from `backend/app/main.py` using:
- `ARTHA_ANDROID_PACKAGE_NAME=in.artha.mobile.artha_mobile`
- `ARTHA_ANDROID_SHA256_FINGERPRINTS=<comma-separated SHA-256 fingerprints>`

Expected JSON payload when configured:
```json
[
  {
    "relation": [
      "delegate_permission/common.handle_all_urls",
      "delegate_permission/common.get_login_creds"
    ],
    "target": {
      "namespace": "android_app",
      "package_name": "in.artha.mobile.artha_mobile",
      "sha256_cert_fingerprints": [
        "<YOUR_SHA256_FINGERPRINT>"
      ]
    }
  }
]
```

---

## 3. Enabling Android Passkeys via HTTPS (Cloudflare Tunnel / Production Domain)

Android Credential Manager requires a **public HTTPS domain** (`localhost` is not accepted by Google Play Services for Digital Asset Links).

`cloudflared.exe` is available at `C:\Program Files (x86)\cloudflared\cloudflared.exe`. Once you have a public HTTPS hostname (e.g., `auth.yourdomain.com` or a Cloudflare Tunnel hostname):

1. **Backend `.env`:**
   ```env
   ARTHA_WEBAUTHN_RP_ID=<your-https-hostname>
   ARTHA_WEBAUTHN_RP_NAME=ARTHA
   ARTHA_WEBAUTHN_ORIGINS=https://<your-https-hostname>,http://localhost:3000,android:apk-key-hash:pPO5mb_Br85vnG3WFebnDFPBt5A28gbSUvD7QGCxyNU
   ARTHA_ANDROID_PACKAGE_NAME=in.artha.mobile.artha_mobile
   ARTHA_ANDROID_SHA256_FINGERPRINTS=A4:F3:B9:99:BF:C1:AF:CE:6F:9C:6D:D6:15:E6:E7:0C:53:C1:B7:90:36:F2:06:D2:52:F0:FB:40:60:B1:C8:D5
   ```
2. **Restart Backend:**
   `docker compose up -d --build backend`
3. **Verify Asset Links over HTTPS:**
   `https://<your-https-hostname>/.well-known/assetlinks.json` must return HTTP `200` with `Content-Type: application/json` (no redirects, no auth).
4. **Launch Flutter pointing to the HTTPS API:**
   ```powershell
   flutter run -d 10BE6D23SY000JR --dart-define=ARTHA_API_URL=https://<your-https-hostname>/v1
   ```
