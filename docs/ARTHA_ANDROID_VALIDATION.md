# ARTHA Android Application Validation

- **Code & API Compatibility**: `apps/mobile` (Flutter 3.50.1 / Dart 3.14.0) targets identical `/v1` contracts (`GUARD`, `ALERT`, `RESPONSE`, `CONNECT`, `SENTINEL`, `TRACE`, `INTEL`), uses `FlutterSecureStorage`, single-flight `Completer` refresh rotation, `android:allowBackup="false"`, and `android:usesCleartextTraffic="false"`.
- **Verified**: `flutter analyze` (0 issues) and `flutter test` (6/6 passed).
- **Blocked**: `flutter build apk` (debug/release) remains **pending** Android SDK installation (`ANDROID_HOME` / `ANDROID_SDK_ROOT` absent on host).
