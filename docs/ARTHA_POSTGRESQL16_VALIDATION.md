# ARTHA PostgreSQL 16 Validation Report (Milestone 16)

**Status:** **BLOCKED ON HOST** (Docker Desktop `com.docker.service` is `Stopped` / `Manual`; no local PostgreSQL 16 binary or service installed on host)

---

## 1. Host Verification Check

- `Get-Service -Name "*postgres*","com.docker.service"` confirmed `com.docker.service` is `Stopped` (`Manual`) and no local PostgreSQL service exists.
- `where.exe psql pg_dump pg_restore` returned no installed PostgreSQL client binaries.
- `tests/test_postgresql_readiness.py` (`2` tests) remained **skipped** (`ARTHA_DATABASE_URL` is not PostgreSQL).

## 2. Prepared PostgreSQL 16 Infrastructure

- `docker-compose.yml` configures `postgres:16-alpine` with persistent volume `artha_pg_data`, `pg_isready` health check, and `infrastructure/postgres/init.sql`.
- `infrastructure/postgres/init.sql` enables `pgcrypto` and provisions least-privilege application role `artha_app` (`NOINHERIT LOGIN`, DML-only grants) separate from migration owner `artha`.
- `docker-compose config -q` validated with exit code `0`.

## 3. Honesty Statement

Live PostgreSQL 16 execution has **not** been claimed because the database daemon could not be started with permitted non-elevated host privileges. Once Docker Desktop or PostgreSQL 16 is started, run:
```powershell
docker compose up -d postgres redis rabbitmq
$env:ARTHA_DATABASE_URL="postgresql+psycopg://artha:<password>@localhost:5432/artha_db"
cd backend; .\.venv\Scripts\alembic.exe upgrade head; .\.venv\Scripts\pytest.exe ..\tests
```
