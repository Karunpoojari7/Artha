# ARTHA Mobile Analyst Application — User Guide

## 1. Signing In
1. Open **ARTHA Console** on Android.
2. Enter your ARTHA GUARD email or phone identifier and password.
3. Configure custom backend URL at build time with `--dart-define=ARTHA_API_BASE_URL=https://api.example/v1` (defaults to `http://10.0.2.2:8000/v1` for Android emulators).

## 2. Workspaces
- **Overview**: Executive alert counts, critical/high queue, open cases, and ARTHA INTEL summary.
- **Alerts**: Filter by severity and status, inspect details, and acknowledge or escalate (analyst/admin) with confirmation dialogs.
- **Cases**: Inspect investigation cases, chronological timeline, and evidence inventory (SHA-256 digests and integrity retrieval without local caching).
- **Tx & INTEL**: Search normalized transactions formatted in INR from integer paise, inspect SENTINEL advisory risk assessments, and review ARTHA INTEL leads.
- **TRACE**: Explore confirmed vs. inferred entities and run bounded forward/backward tracing.
- **Notifications**: View in-app notifications and mark them read (push notifications are not enabled in this release).
