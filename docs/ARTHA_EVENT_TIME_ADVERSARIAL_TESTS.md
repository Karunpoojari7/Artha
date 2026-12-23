# ARTHA Event-Time Adversarial Tests (Milestone 13.3)

**Test Suites:** `tests/test_temporal_detection_and_ablation.py`, `tests/test_temporal_adversarial_and_three_stage.py`

---

## 1. Ten Adversarial Event-Time Scenarios Verified

| # | Scenario | Expected Ordering / Deduplication / History Behaviour | Verification |
| --- | --- | --- | --- |
| 1 | Normal chronological transactions | Sorted by `(occurred_at_utc, str(id))`; strict causal prefix | `test_event_time_adversarial_unit_scenarios` |
| 2 | Out-of-order ingestion | Shuffled input history yields identical `FeatureVector.to_dict()` | `test_event_time_adversarial_unit_scenarios` |
| 3 | Delayed transaction arrival | Late arrivals trigger Stage B/C re-assessment without altering Stage A | `test_adversarial_csv_missing_timestamp_duplicate_ids_and_alert_escalation` |
| 4 | Identical transaction timestamps | Deterministic tie-breaking by `str(id)`; peers included consistently | `test_event_time_adversarial_unit_scenarios` |
| 5 | Duplicate event delivery | `target.id` excluded from `prior`; duplicate list entries do not double-count | `test_event_time_adversarial_unit_scenarios` |
| 6 | Repeated transaction identifiers | `POST /v1/transactions/import` deduplicates repeated `provider_transaction_id` (`duplicate_count == 1`) | `test_adversarial_csv_missing_timestamp_duplicate_ids_and_alert_escalation` |
| 7 | Missing timestamps | Rejected safely at CSV import with `422 CSV_VALIDATION_FAILED` | `test_adversarial_csv_missing_timestamp_duplicate_ids_and_alert_escalation` |
| 8 | UTC and IST timezone boundaries | `18:29 UTC` (`23:59 IST`) is normal; `18:30 UTC` / `00:00 IST` sets `unusual_hour_flag=True` | `test_event_time_adversarial_unit_scenarios` |
| 9 | Sliding-window boundaries | `-900s` (`-15m`) included in `tx_count_15m`; `-901s` excluded; `evaluation_as_of` cutoff enforced | `test_event_time_adversarial_unit_scenarios` |
| 10 | Late-arriving events changing conclusion | Creates new `evolving`/`retrospective` `RiskAssessment` linked via `parent_immediate_assessment_id`; original untouched | `test_adversarial_csv_missing_timestamp_duplicate_ids_and_alert_escalation` |
