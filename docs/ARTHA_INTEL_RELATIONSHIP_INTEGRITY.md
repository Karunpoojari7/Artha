# ARTHA INTEL Relationship Integrity (Milestone 14.1)

- `create_context_relationship()` rejects relationships referencing `EXPIRED` or `REJECTED` indicators (`409 STALE_OR_REJECTED_INDICATOR`).
- Both source and target indicators, plus `linked_case_id` and `linked_alert_id`, enforce ownership and RBAC (`403`/`404`).
- `get_trace_context_relationships()` detects conflicting relationships between the same `(source_indicator_id, target_indicator_id)` pair and sets `contradiction_detected: true` with `contradicts_relationship_ids`.
- Shared IP, domain, device, or hosting associations never automatically merge accounts or entities.
