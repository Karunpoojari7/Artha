# ARTHA Model 1 — UI Implementation Audit

**Date:** 2026-12-26  
**Repository:** `D:\Artha\ARTHA-Platform`  
**Reference Specification:** User-provided ARTHA Model 1 — Scam Detection Engine visual & functional reference (`media_1798262934730_09ca9182.jpg`).

---

## 1. Current Architecture Summary

### 1.1 Backend (`backend/app/modules/artha_scam_detection/`)
- **Routers:** Both `/v1/scam-detection` (`scam_detection_router`) and `/v1/scam-analysis` (`scam_analysis_router`) are mounted in `backend/app/main.py`.
- **Implemented `/v1/scam-analysis/*` endpoints:**
  - `POST /v1/scam-analysis/url` — Offline URL normalization, lexical rules, ML baseline, and threat-intel lookup.
  - `POST /v1/scam-analysis/message` — Redaction, language check, message rules, embedded URL extraction, ML baseline.
  - `POST /v1/scam-analysis/combined` — Combined message + explicit URL analysis.
  - `GET /v1/scam-analysis/history` — User-scoped paginated scan history (`ScamScanHistoryResponse`).
  - `POST /v1/scam-analysis/feedback` — User-scoped feedback submission (`ScamAnalysisFeedbackRequest`).
- **Gap identified for UI replication:**
  - `GET /v1/scam-analysis/scans/{scan_id}` and `GET /v1/scam-analysis/health` are currently only exposed on `/v1/scam-detection/*`, not `/v1/scam-analysis/*`. Exposing them on `scam_analysis_router` (reusing `get_scan_detail` and `scam_detection_health`) allows opening full scan details from Recent Scans and showing real Model Status in the web sidebar/page without duplicating logic.

### 1.2 Web Application (`apps/web`)
- **Framework:** Next.js 16 (App Router), React 19, Tailwind CSS v4, Lucide icons.
- **Design Tokens:** `apps/web/src/styles/design-tokens.css` & `apps/web/src/app/globals.css` already implement ARTHA Ocean Breeze / Light Intelligence Blue (`#EAF3FF`, `#F4F8FF`, `#FFFFFF`, `#0A58CA`, `#0B1B3B`, `#16A085`, `#DC4C55`, `#E6A23C`).
- **Shell (`apps/web/src/components/AppShell.tsx`):** Has left sidebar, notification popover, and user profile menu. Currently lacks the top search bar (`Ctrl + K` quick search/jump) and the bottom-left `ARTHA Guard / Model 1 Active` status card shown in the reference laptop view, as well as dedicated links for `Scan History`, `Threat Insights`, `Fraud Education`, `Model Status`, and `Reports` (or section-aware routing).
- **Scam Detector Page (`apps/web/src/app/scam-detector/page.tsx`):** Currently a single 507-line page with 2 tabs (`Suspicious URL`, `Message / SMS`), a 5/7 split, and bottom table. It does **not** match the reference laptop layout:
  - Missing `Email Content` tab (3 tabs: `Website URL`, `Message / SMS`, `Email Content`).
  - Missing character counter (`N / 5000` or `N / 2048`), labelled example shortcuts (`KYC update`, `UPI payment request`, `Delivery scam`, `Investment offer`), and inline `Analyse` button.
  - Missing the unified **Detection Result Panel** (`Potential Scam Detected` / honest status banner + `Risk Score` bar + `Detected Evidence` list + `Recommended Action` mint card) and **Right Sidebar** (`Recent Scans` with `View All` & click-to-open + `About This Result` card).
  - Monolithic component structure; needs modular reusable components (`ScamCheckerInput`, `AnalysisResultCard`, `RiskIndicator`, `EvidenceItem`, `RecommendedActionCard`, `RecentScanList`, `RiskBadge`, `AnalysisLoadingState`, `EmptyHistoryState`).

### 1.3 Mobile Application (`apps/mobile`)
- **Framework:** Flutter (`material_ui`), `ArthaApiClient`, `AuthController`, `FlutterSecureStorageStore`.
- **Theme (`apps/mobile/lib/core/theme.dart`):** Uses `ArthaColors` (`#EAF3FF`, `#F4F8FF`, `#FFFFFF`, `#0757D5`, `#102B50`, `#DC4C55`, `#16A085`).
- **Customer Flow (`apps/mobile/lib/screens/customer_dashboard_screen.dart` & `scam_detector_screen.dart`):**
  - Currently `CustomerDashboardScreen` is a generic overview with an AppBar icon to push `ScamDetectorScreen`.
  - Does **not** match the two reference smartphone screens:
    1. **Home Screen:** ARTHA header (menu, logo, notification badge), `"Stay Ahead of Financial Scams"` hero banner with shield illustration, 4 navigation shortcuts (`Scan`, `History`, `Alerts`, `Learn`), inline `Check for Potential Scam` card (`Website URL` / `Message / SMS` tabs, input, character counter, `Analyse Now ->` button), `Recent Scans` list (clickable to open result), and 4-tab bottom navigation (`Home`, `Protect`, `Learn`, `Account`).
    2. **Scan Result Screen:** Back button, `Scan Result` title, safe share action, red/amber/blue risk header banner, `Risk Score` progress bar, `Detected Indicators (N)` expandable evidence cards, `Our Recommendation` mint card, feedback controls, and limitations/uncertainty notice.

---

## 2. Planned Modifications

| Area | File(s) | Purpose |
|---|---|---|
| Backend | `backend/app/modules/artha_scam_detection/router.py` | Add `GET /v1/scam-analysis/scans/{scan_id}` and `GET /v1/scam-analysis/health` reusing existing service functions |
| Web Components | `apps/web/src/components/scam-detector/*` | Reusable `RiskBadge`, `ScamCheckerInput`, `AnalysisResultCard`, `RiskIndicator`, `EvidenceItem`, `RecommendedActionCard`, `RecentScanList`, `AboutResultCard`, `AnalysisLoadingState`, `EmptyHistoryState` |
| Web Pages & Shell | `apps/web/src/components/AppShell.tsx`, `apps/web/src/app/scam-detector/page.tsx` | Add search bar (`Ctrl+K`), `ARTHA Guard / Model 1 Active` status badge, and exact 3-column reference Scam Checker workspace |
| Mobile Widgets & Screens | `apps/mobile/lib/widgets/scam_detector_widgets.dart`, `apps/mobile/lib/screens/scam_detector_screen.dart`, `apps/mobile/lib/screens/scam_result_screen.dart`, `apps/mobile/lib/screens/customer_dashboard_screen.dart` | Implement reference Home + Scan Result + Protect/Learn/Account navigation connected to `/v1/scam-analysis/*` |
| Tests | `tests/test_scam_detection_api.py`, `apps/web/src/__tests__/scam_detector.test.tsx`, `apps/mobile/test/scam_detector_test.dart` | Verify all new endpoints, UI states, validation, history opening, feedback, and error handling |
