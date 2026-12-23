# ARTHA ALERT — Correlation, Deduplication & Priority

## 1. Deduplication (`corr-0.1.0`)
- Enforced via `UNIQUE(source_module, source_type, source_ref_id)` on `alert_source_references`, ensuring a single finding cannot generate duplicate alerts.

## 2. Correlation
- Open alerts (`NEW`, `ACKNOWLEDGED`, `IN_REVIEW`, `ESCALATED`) created within the configurable correlation window (`POL-CORR-WINDOW`, default `24` hours) for the same `user_id` and `account_id` sharing at least one `transaction_id` in `alert_source_references` correlate into a single alert.
- Closed alerts (`RESOLVED`, `DISMISSED`) and alerts outside the correlation window never absorb new findings.
- `financial_exposure_minor` uses `max(existing, incoming)` when correlating findings on the same transaction to prevent double-counting.

## 3. Severity vs. Operational Priority
- **Severity:** `CRITICAL`, `HIGH`, `MEDIUM`, `LOW`, `INFORMATIONAL`.
- **Priority (`P1`–`P4`, `0–100`):** Combines severity base score, correlated finding count, financial exposure, and alert age. Priority is an operational triage index, not a probability of fraud. Underlying `sentinel_score` is preserved separately.
