# ARTHA PostgreSQL 16 Execution Report (Milestone 16.1)

**Execution Status:** **BLOCKED ON HOST (NOT EXECUTED)**  
**Exact Host Blocker:**
- `Get-Service -Name "com.docker.service"` $\to$ `Status: Stopped`, `StartType: Manual`.
- `docker ps 2>&1` $\to$ `failed to connect to the docker API at npipe:////./pipe/dockerDesktopLinuxEngine; check if the path is correct and if the daemon is running: open //./pipe/dockerDesktopLinuxEngine: The system cannot find the file specified.`
- No local PostgreSQL service or `psql` / `pg_dump` / `pg_restore` binary is installed on the host.

---

## 1. Required User Action to Unblock

1. Start **Docker Desktop** (or start `com.docker.service` from an elevated Administrator terminal).
2. Run:
   ```powershell
   cd D:\ARTHA\ARTHA-Platform
   docker compose up -d postgres redis rabbitmq
   $env:ARTHA_DATABASE_URL="postgresql+psycopg://artha:<password>@localhost:5432/artha_db"
   cd backend
   .\.venv\Scripts\alembic.exe upgrade head
   .\.venv\Scripts\pytest.exe ..\tests
   ```

*Per ARTHA engineering rules, SQLite results are never substituted for PostgreSQL 16 verification.*
