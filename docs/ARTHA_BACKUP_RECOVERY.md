# ARTHA Backup & Recovery Procedure

## 1. Scope & Completeness Requirement
ARTHA stores relational state in **PostgreSQL** (`artha_db`) and uploaded investigation artifacts in the **Evidence Vault** (`ARTHA_EVIDENCE_DIR`, default `.artha_evidence/`).

> **CRITICAL:** A PostgreSQL database dump without the corresponding `.artha_evidence/` files is **NOT** a complete ARTHA recovery backup. Evidence metadata rows (`case_evidence.sha256_hash`, `storage_key`) require the matching vault files to pass integrity verification during report generation.

## 2. Automated Scripts
- **Backup**: [scripts/backup_artha.ps1](file:///d:/Artha/ARTHA-Platform/scripts/backup_artha.ps1)
  - Creates a PostgreSQL custom-format dump (`pg_dump -Fc`) via `artha-postgres`.
  - Archives `.artha_evidence/` into `artha_evidence.zip`.
  - Generates `SHA256SUMS.txt` for both artifacts.
- **Restore**: [scripts/restore_artha.ps1](file:///d:/Artha/ARTHA-Platform/scripts/restore_artha.ps1)
  - Creates a disposable target database (`artha_db_restore_test`).
  - Restores the dump via `pg_restore --no-owner --exit-on-error`.
  - Extracts `artha_evidence.zip` into `.artha_evidence_restored/`.
  - After restoration, verify Alembic head with `alembic current`.

## 3. Execution Status
- Scripts authored and syntax-checked; live `pg_dump` / `pg_restore` execution against `artha-postgres` remains **pending** until Docker Desktop is started.
