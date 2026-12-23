# ARTHA Backup & Restore Validation (Milestone 16)

**Scripts:** `scripts/backup_artha.ps1`, `scripts/restore_artha.ps1`

---

## 1. Coordinated Recovery Design

1. **PostgreSQL Custom Dump (`pg_dump -Fc`):** Captures schema, migrations, and all relational records.
2. **Evidence Vault Archive (`artha_evidence.zip`):** Archives encrypted `ARTHAENC1` evidence blobs alongside `SHA256SUMS.txt` integrity manifest.
3. **Encryption Key Recovery (Out-of-Band):** `ARTHA_EVIDENCE_KEYS`, `ARTHA_INTEL_HMAC_KEYS`, and `ARTHA_INTEL_AEAD_KEYS` are **never** stored in source control or database backups; they must be recovered from the environment/KMS secret store before restoring encrypted evidence or rekeying indicators.

## 2. Execution Status

- Live `pg_dump` / `pg_restore` execution is **blocked on host** (`com.docker.service` stopped; `pg_dump`/`pg_restore` absent).
