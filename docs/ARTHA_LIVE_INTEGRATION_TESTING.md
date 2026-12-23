# ARTHA Live Frontend-to-Backend Integration Testing

**Date:** 2026-12-23  
**Runtime Database Used:** Isolated disposable SQLite (`.tmp_e2e/artha_e2e.db`, cleaned up post-run; PostgreSQL remains pending Docker Desktop startup)  
**Servers:** FastAPI (`127.0.0.1:8000`) + Next.js 15 production server (`127.0.0.1:3000`)

## 1. Automated Playwright E2E Results
Executed via [scripts/run_live_e2e.ps1](file:///d:/Artha/ARTHA-Platform/scripts/run_live_e2e.ps1) and [apps/web/e2e/artha_live.spec.ts](file:///d:/Artha/ARTHA-Platform/apps/web/e2e/artha_live.spec.ts):

- **3 passed (21.5s)**, **0 console errors**:
  1. Unauthenticated redirect from `/` to `/login`.
  2. Customer role RBAC UI restriction (SENTINEL model training/activation controls hidden) + logout.
  3. Full analyst workflow: Login via ARTHA GUARD (`localStorage` & `sessionStorage` verified empty) -> CONNECT (add connection, grant ingest consent, generate 15 synthetic transactions) -> Transactions (INR formatting & trigger SENTINEL assessment) -> SENTINEL (advisory notice & model controls) -> TRACE (build graph & render SVG) -> Cases (create case, upload SHA-256 evidence, generate report) -> Logout & protected-route redirect.

## 2. Live Defects Found & Fixed
- **Case Creation Schema Mismatch (`apps/web/src/app/cases/page.tsx`)**: Added required `description` field and mapped severity to `priority_level` (`P1`–`P4`) matching `CaseCreateRequest`.
- **Evidence Upload Form Mismatch (`apps/web/src/app/cases/page.tsx`)**: Updated `category` to `"document"` and `access_classification` to `"internal"` matching `artha_response/router.py` `Literal` validators.
- **Single-Flight Token Refresh (`apps/web/src/lib/api.ts`, `auth-context.tsx`)**: Added `registerAuthHandlers` and `refreshPromiseRef` coalescing so concurrent `401` responses share a single `POST /v1/auth/refresh` rotation call without triggering refresh-token reuse detection.
