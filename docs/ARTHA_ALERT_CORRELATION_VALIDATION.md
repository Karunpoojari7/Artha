# ARTHA ALERT Correlation & TRACE Temporal Validation (Milestone 13.2)

**Verified By:** `tests/test_temporal_detection_and_ablation.py::test_alert_correlation_and_trace_temporal_trails`

---

## 1. ALERT Correlation & Lifecycle Guarantees Verified

1. **Idempotent Source Ingestion:** Ingesting the same SENTINEL `assessment_id` twice via `POST /v1/alerts/ingest/sentinel` returns the **same** `Alert.id` and preserves exactly **1** `AlertSourceReference` row (no duplicate alerts or double-counted exposure).
2. **State Machine Enforcement:** Attempting `POST /v1/alerts/{id}/dismiss` directly from `NEW` is rejected with `409 Conflict`; acknowledging first (`NEW -> ACKNOWLEDGED -> DISMISSED`) succeeds cleanly.
3. **Closed/Dismissed Lifecycle Preservation:** Re-ingesting a finding associated with a `DISMISSED` alert does **not** silently reopen the dismissed alert.

---

## 2. TRACE Temporal Money-Trail Validation

1. **Graph Construction:** `POST /v1/trace/graph/build` builds user-scoped `TraceEntity` and `TraceRelationship` records with masked account labels (preventing raw `account_token` exposure in entity search).
2. **Forward & Backward Tracing:** `POST /v1/trace/forward` and `POST /v1/trace/backward` (`max_hops=2`, `max_paths=10`) both reconstruct the inflow (`source_hub@upi -> account`) and pass-through outflow (`account -> mule_dest@upi`) trails (`path_count >= 1`).
3. **Epistemic Separation:** Graph relationships remain explicitly distinguished from confirmed fraud findings and preserve immutable `transaction_id` evidence references.
