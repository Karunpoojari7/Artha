# ARTHA Mobile Analyst Application — Architecture

**Date:** 2026-12-23  
**Target Directory:** `apps/mobile`  
**Stack:** Flutter 3.50.1 / Dart 3.14.0 (Android)

## 1. Architectural Decisions
- **Thin Client Over `/v1` APIs**: Connects directly to the existing FastAPI `/v1` backend (`GUARD`, `CONNECT`, `SENTINEL`, `TRACE`, `ALERT`, `RESPONSE`, `INTEL`). Zero business logic duplication.
- **State & Networking**:
  - `http.Client` wrapper (`ArthaApiClient`) with configurable `ARTHA_API_BASE_URL` (`--dart-define`, default `http://10.0.2.2:8000/v1` for Android emulator), `X-Correlation-ID` generation, and single-flight `Completer`-based refresh-token rotation on `401`.
  - `AuthController` (`ChangeNotifier`) backed by `SecureTokenStore` interface (`FlutterSecureStorageStore` on Android using `flutter_secure_storage`, plus `InMemoryTokenStore` for unit/widget tests).
  - Never stores tokens in `SharedPreferences` or plain files.
- **Design System**: Consistent with `apps/web` — light theme (`#F8FAFC` canvas, `#FFFFFF` cards, `#0F172A` deep navy app bar/rail, `#1D4ED8` restrained blue primary actions). Responsive `NavigationRail` on tablets (`width >= 720`) and bottom `NavigationBar` on phones.
- **Security Controls**:
  - `android:allowBackup="false"` in `AndroidManifest.xml` to prevent cloud/ADB backup of secure state.
  - No automatic caching of downloaded evidence files; no evidence deletion or custody-edit UI.
  - Push notifications are **not** claimed; in-app notifications are fetched from `GET /v1/notifications`.
