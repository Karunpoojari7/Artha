# ARTHA End-to-End Investigation Validation

Executed via `tests/test_pilot_simulation.py::test_pilot_e2e_workflow_and_failure_modes`:
- **Positive Path**: Register/login (`GUARD`) -> connection & `ingest` consent -> CSV import (`CONNECT`) -> risk assessment (`SENTINEL`) -> alert ingest (`ALERT`) -> case creation, AES-256-GCM encrypted evidence upload & 1930 report (`RESPONSE`).
- **Negative & Security Paths**: Duplicate CSV import (`duplicate_count == 10`), revoked consent (`403 Forbidden`), repeated alert ingestion idempotency, cross-user alert/case/evidence denial (`403 Forbidden`), invalid `OPEN -> CLOSED` transition (`409 Conflict`), and `audit_events` completeness.
