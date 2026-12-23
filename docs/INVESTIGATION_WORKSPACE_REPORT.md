# ARTHA Investigation Workspace Report

**Module Scope:** `apps/web/src/app/cases/page.tsx`, `apps/web/src/components/InvestigationContextBar.tsx`, `apps/web/src/app/alerts/page.tsx`, `apps/web/src/app/transactions/page.tsx`, `apps/web/src/app/trace/page.tsx`, `apps/web/src/app/intel/page.tsx`  
**Backend Integration:** ARTHA RESPONSE (`/v1/cases/*`), ARTHA ALERT (`/v1/alerts/*`), ARTHA CONNECT (`/v1/transactions/*`), ARTHA TRACE (`/v1/trace/*`), ARTHA INTEL (`/v1/intel/*`)

---

## 1. Integrated Investigation Workflow

The `InvestigationContextBar` component (`apps/web/src/components/InvestigationContextBar.tsx`) provides persistent cross-module workflow navigation:

`ALERT -> CASE -> TRANSACTIONS -> TRACE -> INTEL -> EVIDENCE -> FINDINGS -> REPORT`

- Retains `?caseId=<uuid>` across `/alerts`, `/cases`, `/transactions`, `/trace`, and `/intel`.
- Allows analysts to escalate an alert directly from `/alerts` (`Open Investigation Case` -> `POST /cases` with `alert_ids: [selected.id]`) and land directly in `/cases?caseId=<newId>`.

## 2. Case Detail Workspace (`apps/web/src/app/cases/page.tsx`)

- **Overview & Links Tab:**
  - Case number, title, priority, severity, status, and custody-verification badge.
  - Server-side lifecycle transitions (`POST /cases/{id}/status`) using valid `CaseTransitionRequest` conclusion categories (`suspicious_activity_identified`, `insufficient_evidence`, `false_positive`, `no_suspicious_activity_established`, `further_investigation_required`).
  - Investigator assignment (`POST /cases/{id}/assign`).
  - Alert linking (`POST /cases/{id}/alerts`), linked INTEL indicators (`/intel/indicators?linked_case_id=...`), recent scope transactions (`/transactions?limit=15`), and chronological timeline (`/cases/{id}/timeline`).
- **Evidence & Custody Tab:** Upload (`POST /cases/{id}/evidence/upload`), attach platform references (`POST /cases/{id}/evidence/reference`), SHA-256 + `AES-256-GCM` encryption indicators, authenticated download (`GET /cases/{id}/evidence/{evId}/download`), and chain-of-custody history/recording (`GET`/`POST /cases/{id}/evidence/{evId}/custody`).
- **Notes & Tasks Tab:** Persisted case notes (`GET`/`POST /cases/{id}/notes`) and task creation (`POST /cases/{id}/tasks`).
- **Findings Tab:** Investigator findings (`POST /cases/{id}/findings`) aligned with `CaseFindingRequest` (`title`, `description`, `category`, `evidential_strength`, `supporting_evidence_ids`).
- **Report Tab:** Live investigation report (`GET /cases/{id}/report`) with custody completeness summary, evidence integrity counts, and JSON export.

## 3. Documented Backend API Limitations

1. **Task Listing:** `POST /cases/{id}/tasks` exists, but no `GET /cases/{id}/tasks` endpoint is exposed by `artha_response/router.py`; newly created tasks are shown in current session state.
2. **Case-Scoped Alert Listing:** `POST /cases/{id}/alerts` links alerts, but no `GET /cases/{id}/alerts` endpoint exists; analysts link/view alerts via `/alerts` with retained `?caseId=`.
