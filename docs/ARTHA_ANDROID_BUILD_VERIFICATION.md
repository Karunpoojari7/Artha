# ARTHA Android Build Verification (Milestone 16.1)

**Flutter & Java Preflight:**
- `Flutter 3.50.1` (`Dart 3.14.0`) at `C:\src\flutter` — `[√]`
- `Java 21.0.10` (`Java HotSpot(TM) 64-Bit Server VM`) — installed
- `flutter analyze` — `No issues found!`
- `flutter test` — `6/6` tests passed (`auth_and_api_test.dart`, `widget_flows_test.dart`)

**Android APK Build Status:** **BLOCKED ON HOST (NOT BUILT)**
- `ANDROID_HOME` and `ANDROID_SDK_ROOT` are unset; `%LOCALAPPDATA%\Android\Sdk` does not exist (`False`).
- `flutter doctor -v` reports: `[X] Android toolchain - develop for Android devices: Unable to locate Android SDK.`
- Required user action: Install Android Studio / Android SDK command-line tools, accept licenses (`flutter doctor --android-licenses`), and run `flutter build apk --debug` in `apps/mobile`.
