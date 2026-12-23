# ARTHA Intelligence Provenance & Epistemic Classification (Milestone 14)

## 1. Source Types

- `system_generated`
- `analyst_submitted`
- `synthetic_imported`
- `external_feed` (future approved integrations only)

## 2. Epistemic Classification Separation

Every `IntelIndicator` records an explicit `epistemic_class` separate from `confidence_level` (`low`, `medium`, `high`):
1. `observed_fact`
2. `derived_indicator`
3. `analyst_hypothesis`
4. `analyst_confirmed` (set only when an authorized analyst/admin transitions status to `VERIFIED`)
5. `unverified_intel` (default on creation)

Unverified indicators are never represented as established fact, and confidence levels are never equated with criminal probability.
