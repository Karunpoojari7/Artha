# ARTHA Backup & Restore Execution Report (Milestone 16.1)

**Execution Status:** **BLOCKED ON HOST (NOT EXECUTED)**

- `scripts/backup_artha.ps1` and `scripts/restore_artha.ps1` require a running `artha-postgres` Docker container (`docker exec artha-postgres pg_dump` / `pg_restore` / `psql`).
- Because `com.docker.service` is `Stopped` (`npipe:////./pipe/dockerDesktopLinuxEngine` unavailable) and `pg_dump`/`pg_restore` are not installed natively on the host, live dump, SHA-256 manifest generation, and disposable-database restore could not be executed.
