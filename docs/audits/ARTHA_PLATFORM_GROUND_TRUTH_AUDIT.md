# ARTHA Platform — Ground-Truth UI/UX, Architecture & Navigation Audit

**Branch:** `main`  
**Audit Date:** 2026-12-30  
**Scope:** Backend (`backend/app/`), Web (`apps/web/`), Mobile (`apps/mobile/`), Shadow Kit (`shadow-kit/`).

---

## 1. Ground-Truth Module Status Table

| Module | Backend | Web | Mobile | Current Status | Verified Findings |
|---|---|---|---|---|---|
| **Authentication & Sessions** | `/v1/auth/*`, `/v1/users/*` (incl. `0018_session_metadata`, `DELETE /v1/auth/sessions/{id}`) | `/login`, `/auth/google/callback`, `/setup`, `/settings` | `login_screen.dart`, `otp_verification_screen.dart`, `mfa_challenge_screen.dart`, `security_settings_screen.dart` | **Implemented & Working** | Cold-start `restoreSession()` fixed to wait on splash and handle Keystore/network errors safely; `FlutterSecureStorage` persists refresh token only; RP ID validation & `TYPE_DATA_ERROR` normalization verified. |
| **Model 1 (Scam Detection)** | `/v1/scam-detection/*`, `/v1/scam-analysis/*` | `/scam-detector` | `scam_detector_screen.dart`, `scam_result_screen.dart`, Home quick scan | **Implemented & Working** | `NO_KNOWN_THREATS_DETECTED` guardrail preserved; `web_risk_enabled=False`; SSRF `validate_outbound_endpoint` enforced. |
| **Model 2 (Transaction Intelligence)** | `/v1/anomalies/*` (`m2-1.0.0` `statistical_behavioral_v1`, plus isolated `m2-1.1.0` calibration) | `/anomalies` (7 views) | `anomaly_tab_view.dart`, `customer_dashboard_screen.dart`, `transactions_intel_screen.dart` | **Implemented & Working** | Duplicate `AppShell` `variant="module2"` retired; `m2-1.0.0` untouched; feedback remains audited-only (`expected_activity`, `suspicious`, `incorrect_context`); `NORMAL != safe`. |
| **CONNECT** | `/v1/connections/*`, `/v1/consents/*`, `/v1/transactions/*` | `/connect`, `/transactions` | `connections_consents_screen.dart`, `Transactions` tab | **Implemented & Working** | `connections_consents_screen.dart` wired to `/v1/connections/*` & `/v1/consents/*`; handles `403` consent-revoked state and confirmation dialogs. |
| **SENTINEL** | `/v1/risk/*` | `/sentinel` | `transactions_intel_screen.dart` (`SENTINEL` tab, analyst-gated) | **Implemented & Working** | Role-gated away from `CUSTOMER` home; distinct `source_module` namespaces verified. |
| **Alerts** | `/v1/alerts/*`, `/v1/notifications/*` | `/alerts` | `alerts_screen.dart`, `notifications_screen.dart`, `AnomalyTabView` Alerts | **Implemented & Working** | `customer` role cannot escalate alerts; notifications accessible from AppBar bell & Quick Actions. |
| **Cases** | `/v1/cases/*` | `/cases` | `cases_screen.dart` (analyst-gated) | **Implemented & Working** | Internal evidence access-classification lock enforced for `customer` role. |
| **Intel** | `/v1/intel/*` | `/intel` | `dashboard_screen.dart`, `transactions_intel_screen.dart` | **Implemented & Working** | Analyst-gated; `validate_outbound_endpoint` SSRF tests pass. |
| **Trace** | `/v1/trace/*` | `/trace` | `trace_screen.dart` (analyst-gated) | **Implemented & Working** | Integrated in `ArthaHomeShell` for analysts/admins. |
| **Shadow Kit** | Standalone `shadow-kit/` | Not exposed in customer web UI | Not exposed in customer mobile UI | **Isolated & Working** | Out-of-band real-data replay & pilot kit; `ruff` + 7 `pytest` tests pass. |

---

## 2. Duplicate Designs & Navigation Defects Resolved

| # | Area / File | Issue Found | Root Cause | Resolution Applied |
|---|---|---|---|---|
| 1 | `apps/web/src/components/AppShell.tsx` | Duplicate deep-navy `variant="module2"` header & `moduleSidebar` stacked alongside default `AppShell`. | Incremental Module 2 redesign added a second shell variant. | Retired `variant="module2"` and `moduleSidebar`; unified all web routes under ONE `AppShell`. |
| 2 | `apps/web/src/app/anomalies/page.tsx` | Module 2 page rendered both a left `moduleSidebar` and a top 7-view tab strip. | Leftover dual navigation from shell variant. | Removed `moduleSidebar`; kept ONE 7-view tab strip, ONE 30-day KPI strip, and ONE Recent Alerts card, plus `?view=` deep-link support. |
| 3 | `apps/mobile/lib/screens/customer_dashboard_screen.dart` | Redundant `"Protection & Intelligence Hub"` card list below Home Quick Actions + scattered inline `Navigator.push` closures. | Incremental feature additions duplicated Quick Actions and Drawer links. | Created typed `ArthaCustomerDestination` router in `apps/mobile/lib/core/customer_router.dart` and removed redundant `"Protection & Intelligence Hub"` card stack. |
| 4 | `apps/mobile/lib/main.dart`, `auth_controller.dart`, `secure_storage.dart` | Cold-start `SplashScreen` raced `restoreSession()`; `readRefreshToken()` was outside `try/catch`. | `unawaited(restoreSession())` ran concurrently with fixed 2.2s splash timer. | `ArthaMobileApp` awaits `restoreSession()` before leaving splash; `FlutterSecureStorageStore` safely handles Keystore errors and preserves tokens on transient `504`/network errors. |
| 5 | `apps/web/src/app/page.tsx` | Executive Overview lacked direct Quick Action cards for `Transactions`, `Investigation`, and `Behavioural Profile`. | Dashboard showed KPIs/charts only. | Added Welcome banner + 3 Primary Quick Actions (`Transactions`, `Investigation`, `Behavioural Profile`) + organized platform links. |

---

## 3. Route Verification Matrix

| Destination | Web Route | Mobile Route (`ArthaCustomerDestination`) | Home Access | Drawer / Sidebar Access | Back / Auth Guard |
|---|---|---|---|---|---|
| **Home / Overview** | `/` | `home` (Tab 0) | Default | Yes | Auth required |
| **Transactions** | `/transactions` | `transactions` (Tab 1) | Quick Action | Yes | Auth required |
| **Investigation** | `/anomalies?view=investigation` | `investigation` / `intelligence` (Tab 2) | Quick Action | Yes | Auth + Consent |
| **Behavioural Profile** | `/anomalies?view=profile` | `behaviourProfile` | Quick Action | Yes | Auth + Consent |
| **Scam Detection** | `/scam-detector` | `scamScanner` | Quick Action + Card | Yes | Auth required |
| **CONNECT & Consents** | `/connect` | `connectionsConsents` | Account -> My Accounts | Yes | Auth required |
| **Alerts & Notifications** | `/alerts` | `alerts` | Quick Action + Bell | Yes | Auth required |
| **Security & Active Sessions** | `/settings` | `securitySettings` | Account -> Security & Login | Yes | Auth required |
| **Analyst Ops (SENTINEL/Cases/Intel/Trace)** | `/sentinel`, `/cases`, `/intel`, `/trace` | `analystConsole` (`ArthaHomeShell`) | Role-gated (`analyst`/`admin`) | Role-gated | Auth + MFA posture |
