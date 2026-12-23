# ARTHA ALERT — Security, Correlation & Lifecycle Review

**Review Date:** 2026-12-23  
**Reviewed Scope:** `backend/app/modules/artha_alert/` (`engine.py`, `notifications.py`, `schemas.py`, `service.py`, `router.py`) and `0006_artha_alert.py`.

## 1. Findings & Resolutions

| ID | Severity | Area | Finding | Resolution |
|---|---|---|---|---|
| A-01 | High | Lifecycle Concurrency | `transition_alert_status` and `escalate_alert` mutated `alert.status` without an atomic compare-and-swap predicate. | Added atomic `UPDATE alerts ... WHERE id = :id AND status = :prev_status` with `rowcount == 1` check, raising `409 CONCURRENT_STATUS_CONFLICT` on concurrent modification. |
| A-02 | Medium | Correlation Window | `_find_correlatable_open_alert` had no time-window bound on `Alert.created_at`. | Added configurable `POL-CORR-WINDOW` (default 24 hours) so stale open alerts do not absorb unrelated future findings. |
| A-03 | Medium | Idempotency & Concurrency | `ingest_trace_alert` lacked `IntegrityError` concurrent-duplicate recovery; `escalate_alert` allowed repeated escalation on an already `ESCALATED` alert; `assign_alert` sent duplicate notifications on same-analyst reassignment. | Added `IntegrityError` recovery to `ingest_trace_alert`, `409 ALREADY_ESCALATED` guard in `escalate_alert`, and idempotent no-op return in `assign_alert`. |

## 2. Verification & PostgreSQL Status
- **Ruff (`ruff check app ../intelligence ../tests`):** Passed (`0` errors).
- **Pytest (`pytest -v`):** **47 passed** (45 existing + 2 new security/concurrency/correlation tests in `tests/test_artha_alert_security.py`).
- **PostgreSQL Verification Status:** **Pending live PostgreSQL execution** (Docker Desktop daemon stopped on host; verified on isolated SQLite).
