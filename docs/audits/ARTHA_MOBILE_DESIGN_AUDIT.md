# ARTHA Mobile — UI Consistency & Component Consolidation Audit

**Project:** `D:\Artha\ARTHA-Platform\apps\mobile`  
**Audit Date:** 2026-12-30  
**Reference Palette:** Ocean Breeze (`#0B3D91` navy, `#3BA7F2` blue, `#7FE7D6` mint, `#E8F6FF` background, `#FFFFFF` card, `#102344` text).

---

## 1. Identified UI & Layout Defects

| # | File | Defect | Cause | Fix Applied |
|---|---|---|---|---|
| 1 | `lib/core/theme.dart` | `ArthaColors.primary` was `#0757D5` instead of `#0B3D91`, `secondary` was `#1265E8` instead of `#3BA7F2`, `mint` was missing, and spacing/radii tokens were not centralized. | Theme tokens evolved across v1/v2 without unifying `ArthaSpacing` and `ArthaRadii`. | Standardized `ArthaColors` (`#0B3D91`, `#3BA7F2`, `#7FE7D6`, `#E8F6FF`, `#FFFFFF`, `#102344`) and added `ArthaSpacing` + `ArthaRadii`. |
| 2 | `lib/widgets/artha_widgets.dart` | `MetricCard` rendered `value` at fixed `fontSize: 22` without `FittedBox`, causing `INSUFFICIENT_DATA` to wrap awkwardly in 2-column grids; lacked shared `ArthaSectionHeader`, `ArthaQuickActionCard`, `ArthaTransactionTile`, and `ArthaInfoCard`. | Individual screens built inline `Container`/`Card`/`ListTile` variants. | Added `FittedBox(fit: BoxFit.scaleDown)` to `MetricCard` and introduced `ArthaSectionHeader`, `ArthaQuickActionCard`, `ArthaTransactionTile`, and `ArthaInfoCard`. |
| 3 | `lib/screens/customer_dashboard_screen.dart` (Transactions tab) | Missing heading/explanation, missing search field and Debit/Credit filter, oversized empty card with no CONNECT CTA. | Tab was added as a minimal list wrapper. | Redesigned with heading, explanation, search input, compact `All`/`Anomalous`/`Normal` + `All`/`Debit`/`Credit` filters, `ArthaTransactionTile`, and a designed empty state with an `Open CONNECT` button. |
| 4 | `lib/screens/customer_dashboard_screen.dart` (Account & Drawer) | Account tab stacked all rows in one undifferentiated card; Drawer was tall and repeated bottom nav items with inconsistent spacing. | Incremental `ListTile` additions without section headers. | Grouped Account into `Profile`, `Financial connections`, `Security`, `Preferences`, `Support`, `About`, `Account action`; compacted Drawer into 5 focused groups with `dense: true` rows. |
| 5 | `lib/screens/anomaly_tab_view.dart` | Overview `MetricCard` for `Baseline` wrapped `INSUFFICIENT_DATA` awkwardly; Model 2 banner repeated inside every sub-view; `SegmentedButton` in `Run Check` could clip on narrow screens. | Fixed font size and redundant banners. | Used `StatusBadge` / `FittedBox` in Overview KPIs, compact `ChoiceChip` tab strip, and consistent `ArthaSpacing` padding across all 7+ views. |

---

## 2. Component Consolidation Plan

- **Reused & Enhanced:** `StatusBadge`, `MetricCard`, `EmptyPanel`, `ErrorPanel`, `confirmActionDialog` in `lib/widgets/artha_widgets.dart`.
- **Added Shared Widgets:** `ArthaSectionHeader`, `ArthaQuickActionCard`, `ArthaTransactionTile`, `ArthaInfoCard` in `lib/widgets/artha_widgets.dart`.
- **Single Router Preserved:** `ArthaCustomerDestination` + `openCustomerDestination(...)` in `lib/core/customer_router.dart`.
- **Backend / Scoring Untouched:** `statistical_behavioral_v1` (`m2-1.0.0`), Model 1, CONNECT consent enforcement, and GUARD session/passkey logic remain untouched.
