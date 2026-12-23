# ARTHA Mobile Analyst Application — Testing Report

**Date:** 2026-12-23  
**Environment:** Flutter 3.50.1, Dart 3.14.0, Java JDK 21.0.10

## 1. Automated Verification
- **Unit & API Lifecycle (`test/auth_and_api_test.dart`)**:
  - Integer paise -> INR formatting (`formatPaiseToInr`).
  - Login, single-flight `Completer` refresh-token rotation on concurrent `401`s, and logout clearing `SecureTokenStore`.
  - Failed refresh clearing tokens and flagging `sessionExpired`.
- **Widget, RBAC & Evidence Access (`test/widget_flows_test.dart`)**:
  - Unauthenticated `LoginScreen` -> Analyst login -> Dashboard metrics & INTEL summary.
  - Customer role RBAC: `Escalate` hidden on Alert detail; `Icons.lock_outline` shown on `internal` evidence.

## 2. Android Build Status
- **Blocker**: `ANDROID_HOME` / `ANDROID_SDK_ROOT` is not configured and `$LOCALAPPDATA\Android\Sdk` is not installed on this Windows host, so `flutter build apk` (debug/release) could not be executed.
