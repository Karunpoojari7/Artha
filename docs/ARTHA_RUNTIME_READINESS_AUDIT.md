# ARTHA Runtime & Deployment Readiness Audit

**Date:** 2026-12-23  
**Milestone:** Milestone 9 — Database, Live Integration & Deployment Readiness  
**Baseline Commits:** `a04535c` (Milestone 7), `cb4376a` (Milestone 8)

## 1. Environment & Repository Audit Summary

| Area | Current State | Findings & Gaps |
|---|---|---|
| **Git Repository** | Clean on `main` (`cb4376a`) | All Milestones 0–8 committed sequentially. |
| **Backend Config (`backend/app/core/config.py`)** | Pydantic `Settings` (`ARTHA_` prefix) | Default `jwt_secret_key` includes `CHANGE_ME_...` (blocked by validator in `staging`/`production`, allowed in `development`). Default `database_url` targets `postgresql+psycopg://artha:artha_dev_password@localhost:5432/artha_db`. |
| **Database Engine (`backend/app/core/database.py`)** | SQLAlchemy 2.x + `pool_pre_ping=True` | `create_db_engine` supports PostgreSQL and SQLite (`check_same_thread=False`). Explicit `pool_size` / `max_overflow` not yet tuned for production concurrency. |
| **Alembic (`backend/alembic.ini`, `0001`–`0007`)** | 7 migrations covering 39 tables | `sqlalchemy.url` injected dynamically from `get_settings().database_url` in `alembic/env.py`. Previously verified only against SQLite. |
| **Docker Compose (`docker-compose.yml`)** | PostgreSQL 16-alpine, Redis 7-alpine, RabbitMQ 3-alpine, FastAPI | Persistent volume `artha_pg_data` and healthchecks configured. Docker Desktop daemon was initially stopped on host. |
| **Frontend (`apps/web`)** | Next.js 15.5.31, React 19, Tailwind v4 | `API_BASE_URL` defaults to `http://localhost:8000/v1` (`NEXT_PUBLIC_ARTHA_API_URL`). Tokens held strictly in React memory (`AuthProvider`). No browser E2E suite (Playwright) yet. |
| **Auth Lifecycle** | In-memory access + refresh tokens | `AuthProvider` stores `refreshToken` in React state, but `apiRequest` does not yet auto-refresh an expired 401 access token or deduplicate concurrent refresh calls. |
| **Evidence Vault** | Local filesystem (`.artha_evidence/`) | Must be backed up alongside PostgreSQL; DB backup alone is insufficient for full recovery. |

## 2. Action Items for Milestone 9
1. Start Docker Desktop / PostgreSQL 16 (`artha-postgres`) and verify connectivity & volume persistence.
2. Execute full Alembic migration chain `0001 -> 0007` and downgrade/re-upgrade on a disposable PostgreSQL database.
3. Run complete backend `pytest` suite against PostgreSQL plus PostgreSQL-specific concurrency/rollback tests.
4. Enhance `AuthProvider` / `apiRequest` with safe in-memory single-flight refresh-token rotation on `401` (without touching `localStorage`/`sessionStorage`).
5. Verify live Next.js <-> FastAPI <-> PostgreSQL workflows and add automated Playwright browser tests.
6. Demonstrate `pg_dump` / `pg_restore` backup & recovery and document operational/deployment readiness.
