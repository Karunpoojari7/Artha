# ARTHA — Milestone 2 Security & Data Integrity Review

**Review Date:** 2026-12-23  
**Reviewed Scope:** Milestone 1 (`ARTHA GUARD`) & Milestone 2 (`ARTHA CONNECT`) source code, ORM models, Alembic migrations, routers, services, and tests.

## 1. Findings & Resolutions

| ID | Severity | Area | Finding | Resolution |
|---|---|---|---|---|
| F-01 | High | Consent Enforcement | `verify_active_consent` did not validate `consent.provider_id` against `connection.provider_id` (when `connection_id` was null) nor `consent.scope["transactions"]`. | Updated `verify_active_consent` in `artha_connect/service.py` to enforce both provider match (`403 CONSENT_PROVIDER_MISMATCH`) and transaction scope (`403 CONSENT_SCOPE_DENIED`). |
| F-02 | Medium | Concurrency & Rollback | `import_csv_statement` lacked savepoints for concurrent duplicate inserts (`IntegrityError`) and explicit `SQLAlchemyError` rollback handling. | Added `with db.begin_nested():` per-row savepoints catching `IntegrityError` as duplicate count, and `try ... except SQLAlchemyError: db.rollback()` returning `500 IMPORT_FAILED`. |
| F-03 | Medium | CSV Input Validation | `counterparty`, `upi_reference`, `merchant_name`, `merchant_category`, `provider_transaction_id`, and `description` lacked explicit length checks matching PostgreSQL `VARCHAR` column limits. | Added explicit length validation in `artha_connect/normalizer.py` so oversized fields fail as row-level CSV validation errors (`422`) rather than PostgreSQL `DataError`. |
| F-04 | Low | Deduplication Clarity | `fingerprint` was computed even when `provider_transaction_id` was present. | Made `provider_transaction_id` authoritative when present (`fingerprint=None`) and reserved `fingerprint` for rows lacking `provider_transaction_id`. |

## 2. Deduplication Strategy & Limitations

- **Authoritative Key (`provider_transaction_id` present):** Deduplicated via `UNIQUE(account_id, provider_transaction_id)`.
- **Fallback Fingerprint (`provider_transaction_id` absent):** Deterministic SHA-256 over `(account_id, occurred_at_utc, amount_minor, direction, upi_reference, counterparty, merchant_name, description, occurrence_index)` with `UNIQUE(account_id, fingerprint)`.
- **Behavior:**
  - Two legitimate identical-looking rows in the *same* CSV receive `occurrence_index = 0, 1` and are both preserved.
  - Re-uploading the *same* CSV (including with reordered rows) reproduces `occurrence_index = 0, 1` and deduplicates all rows.
- **Known Limitation:** Without a `provider_transaction_id` or `upi_reference`, two separate CSV uploads each containing a single identical `(timestamp, amount, direction, counterparty, description)` row cannot be distinguished by a stateless parser and the second upload will be treated as a duplicate.

## 3. Final Consent-Scope Semantics

- `verify_active_consent(..., required_operation="ingest")` enforces:
  1. Ownership of the consent (`enforce_ownership`).
  2. Active, unrevoked, unexpired consent status.
  3. Connection & provider match (`consent.connection_id` when set, and `consent.provider_id == connection.provider_id`).
  4. Exact operation scope: for `"ingest"`, `consent.scope.get("transactions")` must be `"ingest"` or `"write"`. `"read"` alone, booleans, missing keys, or `"none"` are rejected with `403 CONSENT_SCOPE_DENIED`.

## 4. SQLAlchemy Transaction Boundaries & Rollback Behavior

- **Outer Transaction Owner:** The FastAPI request-scoped `Session` (`get_db`) owns the outer transaction for `import_csv_statement`.
- **Nested Savepoints:** Each row insert (`RawTransactionRecord` + `Transaction`) runs inside `with db.begin_nested():`. A concurrent `IntegrityError` rolls back only that row's savepoint and increments `duplicate_count`, leaving the outer transaction intact so valid rows in the same batch still commit.
- **Full Rollback on DB Failure:** Any `SQLAlchemyError` outside the savepoint triggers `db.rollback()`, rolling back `ImportBatch`, `RawTransactionRecord`, `Transaction`, and `FinancialConnection` coverage updates atomically so zero partial records are committed.

## 5. Verification & PostgreSQL Status

- **Ruff (`ruff check app ../tests`):** Passed (`0` errors).
- **Pytest (`pytest -v`):** **27 passed** (verified on isolated SQLite, including read-only consent rejection across CSV import, synthetic ingestion, and manual creation, plus nested savepoint isolation and outer transaction rollback).
- **PostgreSQL Status:** **Pending live PostgreSQL execution** (Docker Desktop daemon is not running on the local host). Column types (`Uuid`, `BigInteger`, `JSON().with_variant(JSONB(), "postgresql")`, explicit string lengths) and Alembic `0001`–`0003` upgrade/downgrade paths were verified for PostgreSQL compatibility.
