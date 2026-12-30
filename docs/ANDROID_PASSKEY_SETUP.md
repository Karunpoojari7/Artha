# ARTHA Android Passkey (FIDO2 / WebAuthn) & Digital Asset Links Setup

Android Credential Manager requires a valid HTTPS Relying Party ID (`rp.id`) and a matching Digital Asset Links manifest at:

```text
https://<WEBAUTHN_RP_ID>/.well-known/assetlinks.json
```

## 1. Backend Environment Variables

Configure these in `backend/.env` (never commit secrets):

- `ARTHA_WEBAUTHN_RP_ID=<your-public-https-domain>` (bare domain only — no `https://`, no path, no port, no IP, and not `localhost` for Android devices)
- `ARTHA_WEBAUTHN_RP_NAME=ARTHA`
- `ARTHA_WEBAUTHN_ORIGINS=https://<your-public-https-domain>,android:apk-key-hash:<base64url-sha256>`
- `ARTHA_ANDROID_PACKAGE_NAME=in.artha.mobile.artha_mobile`
- `ARTHA_ANDROID_SHA256_FINGERPRINTS=<COLON_SEPARATED_SHA256>`

The FastAPI backend serves `/.well-known/assetlinks.json` automatically in `backend/app/main.py` using `ARTHA_ANDROID_PACKAGE_NAME` and `ARTHA_ANDROID_SHA256_FINGERPRINTS`.

### `assetlinks.json` Template (`https://<rp.id>/.well-known/assetlinks.json`)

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
        "<REPLACE_WITH_SIGNING_CERT_SHA256>"
      ]
    }
  }
]
```

## 2. Signing Certificate Fingerprints (Debug vs. Release)

- **Debug builds** (`apps/mobile/android/app/build.gradle.kts` `applicationId = "in.artha.mobile.artha_mobile"`):
  ```powershell
  keytool -list -v -keystore "$env:USERPROFILE\.android\debug.keystore" -alias androiddebugkey -storepass android -keypass android
  ```
- **Release / Google Play App Signing**:
  Copy the **App signing key certificate** SHA-256 fingerprint from Google Play Console (or your release keystore) into `ARTHA_ANDROID_SHA256_FINGERPRINTS`. Never publish debug certificate fingerprints as release fingerprints.

## 3. Verification

1. Confirm `GET https://<ARTHA_WEBAUTHN_RP_ID>/.well-known/assetlinks.json` returns HTTP `200` with `package_name: "in.artha.mobile.artha_mobile"` and your SHA-256 fingerprint.
2. Confirm `POST /v1/auth/passkeys/register/options` returns `rp.id` equal to your bare HTTPS domain.
3. Note: Passkeys are FIDO2/WebAuthn credentials bound to `rp.id`, separate from local device biometric/screen lock (`local_auth`).
