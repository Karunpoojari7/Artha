# ARTHA RESPONSE — Security & Integrity Review

**Review Date:** 2026-12-23  
**Reviewed Scope:** `artha_response/` (`lifecycle.py`, `evidence_store.py`, `schemas.py`, `service.py`, `router.py`), `0007_artha_response.py`, and `tests/test_artha_response*.py`.

## 1. Findings & Resolutions

| Classification | ID | Area | Finding & Resolution |
|---|---|---|---|
| Confirmed Defect | R-01 | Upload Streaming | `router.py` read full upload into memory before size check. Fixed with 64 KB streaming chunks and `413` abort above 10 MB. |
| Confirmed Defect | R-02 | Orphaned Files & Atomicity | Failed DB registration after file write left orphaned files on disk, and writes were non-atomic. Fixed with `tempfile` + `os.replace` atomic writes and `delete_evidence_file` cleanup on `SQLAlchemyError`. |
| Confirmed Defect | R-03 | PDF & Symlink Safety | Added `%%EOF` trailer + active PDF token (`/JavaScript`, `/JS`, `/Launch`, `/OpenAction`, `/AA`) rejection, explicit symlink checks, and `sanitize_download_filename` for `Content-Disposition`. |
| Confirmed Defect | R-04 | Service-Layer RBAC | `assign_case`, `transition_case_status`, `record_custody_event`, and `add_case_finding` now enforce `_require_investigator_role` inside `service.py` itself. |
| Confirmed Defect | R-05 | Custody & Access | `record_custody_event` now validates `new_custodian_id` (`analyst`/`admin`) and tracks `previous_custodian_id` on `transferred` events; `download_and_verify_evidence` blocks `internal` evidence for non-investigators. |
| Verified Control | R-06 | Lifecycle CAS | Atomic `UPDATE investigation_cases ... WHERE id = :id AND status = :prev` prevents concurrent status races (`409 CONCURRENT_CASE_CONFLICT`). |
| Potential Risk | R-07 | DB-Level Immutability | Append-only custody/timeline behavior is enforced at the application/API layer; privileged DBAs could still alter rows without external WORM/signing controls. |
| Deferred Capability | R-08 | Report Versioning & Signing | Formal report versioning, supervisor approval sign-off, and immutable signed PDF exports are deferred to a later milestone. |

## 2. Verification & PostgreSQL Status
- **Ruff (`ruff check app ../intelligence ../tests`):** Passed (`0` errors).
- **Pytest (`pytest -v`):** **51 passed** (48 existing + 3 adversarial tests in `tests/test_artha_response_security.py`).
- **PostgreSQL Verification Status:** **Pending live PostgreSQL execution** (Docker Desktop daemon stopped on host; verified on isolated SQLite).
