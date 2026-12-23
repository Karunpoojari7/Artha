# ARTHA INTEL — System Architecture

**Date:** 2026-12-23  
**Module Path:** `backend/app/modules/artha_intel/`  
**API Prefix:** `/v1/intel`

## 1. Architectural Principles
- **Complementary Layer**: ARTHA INTEL consumes read-only authorized data from GUARD, CONNECT, SENTINEL, TRACE, ALERT, and RESPONSE. It never replaces or mutates SENTINEL risk scores or historical TRACE graphs.
- **No Guilt Determinations**: All outputs are investigative leads with explicit confidence/evidential strength, limitations, and uncertainty notes.
- **Bounded Execution**: Queries enforce `max_transactions` (default 2,000, max 5,000), `window_days` (1–365), and bounded graph depth.
- **No Exposure Double-Counting**: Financial exposure across correlated findings is computed over the deduplicated set of unique `transaction_id`s.

## 2. Database Schema (`0008_artha_intel.py`)
- `intel_analyses`: Run metadata, owner user ID, time window, engine/feature/scoring versions, deduplicated exposure (`BigInteger` paise), summary JSON.
- `intel_findings`: Deterministic pattern & correlation findings with `fingerprint` uniqueness per owner, `detection_category`, `evidential_strength`, `intel_score`, `explanation`, `limitations_json`, `suggested_actions_json`, `review_status`.
- `intel_correlations`: Provenance links to `SENTINEL`, `TRACE`, `ALERT`, `CONNECT`, and `RESPONSE` source IDs.
- `intel_recommendations`: Prioritized investigative next steps and linked `alert_id` / `case_id`.
- `intel_review_events`: Append-only audit log of analyst reviews (`RELEVANT`, `NOT_RELEVANT`), observations, and alert/case links.

## 3. Scoring Separation
`intel_score` (0–100, `intel-score-v1.0`) measures **investigative lead priority** based on pattern severity weight, unique transaction evidence count, cross-module corroboration count, and deduplicated exposure tier. It is **not** a calibrated probability of fraud and never overwrites SENTINEL's `score`.
