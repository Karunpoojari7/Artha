# Model 1 — Next.js Web Integration (`apps/web`)

- **Page:** `apps/web/src/app/scam-detector/page.tsx` (`/scam-detector`)
- **Navigation:** `Scam Detector` entry in `AppShell.tsx` sidebar (`customer`, `analyst`, `admin`).
- **Design & UX:** Uses `AppShell`, `PageHeader`, `Card`, `Tabs`, `Button`, `Alert`, `Badge`, `DataTableShell` (Design System v2.0 tokens). Calls `/v1/scam-analysis/url`, `/v1/scam-analysis/message`, `/v1/scam-analysis/history`, and `/v1/scam-analysis/feedback`. Never renders a green `"Safe"` badge for `low` risk (`"NO KNOWN INDICATORS"` / `"No known suspicious indicators detected"` + explicit `uncertainty_statement`).
- **Component Tests:** `apps/web/src/__tests__/scam_detector.test.tsx`.
