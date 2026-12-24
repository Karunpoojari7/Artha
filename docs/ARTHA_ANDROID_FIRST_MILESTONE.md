# ARTHA Android First Milestone Report

**Date:** 2026-12-24  
**Project:** `apps/mobile` (`in.artha.mobile.artha_mobile`)  
**Environment:** Flutter `3.50.1`, Dart `3.14.0`, Android SDK `D:\Android\Sdk`, Java `21`, AVD `artha_pixel_api35` (`emulator-5554`, Android 15 / API 35).

---

## 1. Design System & Branding Implemented

- **Palette (ARTHA Ocean Breeze)** in `apps/mobile/lib/core/theme.dart`:
  - Primary: `#0B3D91`
  - Secondary: `#3BA7F2`
  - Accent: `#7FE7D6`
  - Background: `#E8F6FF`
  - Surface: `#FFFFFF`
  - Primary Text: `#102344`
- **ARTHA Logo (`apps/mobile/lib/widgets/artha_logo.dart`):** Implemented via `CustomPainter` matching the Ocean Breeze vector mark (gradient `A` silhouette, inner apex cutout, ascending 3-node financial line chart, 3 vertical bars, and diagonal Ocean Breeze arc).
- **Typography:** Material 3 sans-serif hierarchy configured cleanly without inventing missing font files.

---

## 2. First Five Screens Implemented

1. **Animated Splash Screen (`apps/mobile/lib/screens/splash_screen.dart`):** Animated Ocean Breeze gradient composition, centered `ArthaLogo` reveal, `"Your money. Your intelligence."` tagline, and smooth transition to Onboarding.
2. **Onboarding Screen (`apps/mobile/lib/screens/onboarding_screen.dart`):** Three Ocean Breeze slides (*Stay Ahead of Financial Threats*, *Track. Detect. Protect.*, *Instant Alerts & Action*) with page indicators, Skip, Next, and Get Started controls.
3. **Login Screen (`apps/mobile/lib/screens/login_screen.dart`):** Multi-method sign-in supporting Password (`POST /v1/auth/mobile/login`), Email OTP (`POST /v1/auth/otp/email/request`), Mobile OTP (`POST /v1/auth/otp/phone/request`), and Google OIDC PKCE (`GET /v1/auth/google/start`). Displays accurate configuration/error messages when external providers are unconfigured.
4. **OTP Verification Screen (`apps/mobile/lib/screens/otp_verification_screen.dart`):** 6-digit OTP entry for Email or Mobile, resend cooldown timer, and verification against `POST /v1/auth/mobile/otp/email/verify` and `POST /v1/auth/mobile/otp/phone/verify`.
5. **Customer Dashboard (`apps/mobile/lib/screens/customer_dashboard_screen.dart`):** Ocean Breeze protection overview for `customer` accounts fetching real backend endpoints (`/connections`, `/transactions?limit=10`, `/alerts`, `/alerts/dashboard/metrics`) while preserving `ArthaHomeShell` for `analyst` / `admin` roles.

---

## 3. API & Security Configuration

- **Emulator Host:** `ArthaApiClient.defaultBaseUrl` defaults to `http://10.0.2.2:8000/v1` and is configurable via `--dart-define=ARTHA_API_BASE_URL=...`.
- **Network Security (`apps/mobile/android/app/src/main/res/xml/network_security_config.xml`):** Enforces HTTPS globally (`<base-config cleartextTrafficPermitted="false" />`) while permitting cleartext HTTP strictly for local emulator/loopback hosts (`10.0.2.2`, `localhost`, `127.0.0.1`).
- **Secure Storage:** Access and refresh tokens are persisted exclusively via `FlutterSecureStorageStore` (Android Keystore-backed storage).

---

## 4. Verification Results

- **`flutter analyze`:** `No issues found!`
- **`flutter test`:** `7` tests passed (`auth_and_api_test.dart` + `widget_flows_test.dart`, covering Splash -> Onboarding -> Login -> Analyst Dashboard, Email OTP -> OtpVerification -> Customer Dashboard, Google OIDC unconfigured `503` handling, and customer RBAC gates).
- **`flutter build apk --debug`:** Succeeded (`build\app\outputs\flutter-apk\app-debug.apk`).
- **Emulator Runtime (`emulator-5554`, `artha_pixel_api35`):** Installed (`Success`), launched cleanly, and verified rendered screens:
  - `docs/screenshots/mobile/02_onboarding.png`
  - `docs/screenshots/mobile/03_login.png`

---

## 5. Blockers & Notes

- Live third-party Google OIDC login and live SMS/Email OTP delivery on Android require provisioning `ARTHA_GOOGLE_CLIENT_ID`, `ARTHA_GOOGLE_CLIENT_SECRET`, and webhook provider credentials on the backend.
- Note: Cold-booting `artha_pixel_api35` with `-gpu swiftshader_indirect` exited unexpectedly after launching the app; switching to `-gpu host` (NVIDIA RTX 3050) stabilized the emulator cleanly.
