# ARTHA ALERT — Security Review

- **Ownership & RBAC:** Enforced via ARTHA GUARD (`get_current_user`, `require_roles`, `enforce_ownership`).
- **Immutability:** `alert_lifecycle_events`, `alert_assignments`, `alert_comments`, and `alert_escalations` are append-only with no edit/delete endpoints; internal notes (`is_internal=true`) are hidden from customers.
- **Rollback & Concurrency:** `ingest_sentinel_alert` and `ingest_trace_alert` handle `IntegrityError` and `SQLAlchemyError` with full `db.rollback()`.
- **PostgreSQL Verification Status:** Pending live PostgreSQL execution (Docker Desktop daemon stopped on host; verified on isolated SQLite).
