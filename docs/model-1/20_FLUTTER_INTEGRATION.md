# Model 1 — Flutter Mobile Integration (`apps/mobile`)

- **Screen:** `apps/mobile/lib/screens/scam_detector_screen.dart` (`ScamDetectorScreen`)
- **Entry Point:** Radar icon button (`Scam Detector`) in `CustomerDashboardScreen` AppBar (`apps/mobile/lib/screens/customer_dashboard_screen.dart`).
- **Design & UX:** Uses `ArthaColors` (Design System v2.0), URL/Message `SegmentedButton`, loading state, offline/error message, `NO KNOWN INDICATORS` label (never a green "Safe" badge on absence of matches), explicit `uncertainty_statement` box, prioritized indicators, safe next actions, recent scan history, and feedback buttons.
- **Widget Test:** `apps/mobile/test/scam_detector_test.dart`.
