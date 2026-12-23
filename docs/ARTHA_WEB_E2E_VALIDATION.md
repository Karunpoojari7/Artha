# ARTHA Web E2E Validation Report (Milestone 17)

**Spec:** `apps/web/e2e/artha_live.spec.ts`  
**Runner:** `scripts/run_live_e2e.ps1` (isolated SQLite DB migrated `0001`–`0009` + live FastAPI `:8000` + Next.js `:3000`)

---

## 1. Verified Live Browser Flows

1. Unauthenticated access to `/` redirects to `/login`.
2. Customer role RBAC: sees `/sentinel` advisory notice without analyst-only `Train Baseline` control; signs out cleanly.
3. Full Analyst Investigation Workflow:
   - Login -> zero `localStorage`/`sessionStorage` tokens -> Dashboard `Executive Overview`
   - `CONNECT`: add connection -> grant ingest consent -> CSV preview & commit -> generate 15 synthetic transactions
   - `Transactions`: inspect INR formatting -> run SENTINEL assessment
   - `SENTINEL` & `TRACE`: verify advisory notice + interactive SVG graph build
   - `Cases`: create case -> upload evidence (`SHA-256` & custody) -> generate report
   - `Alerts` & `INTEL`: inspect Alert Management -> run `Compare Sources` on `conflict-domain.example` (`CONFLICT DETECTED`)
   - Session reload redirects to `/login`; re-login + explicit Sign out revokes session.
