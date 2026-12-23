# ARTHA INTEL — Security & Governance Review

**Date:** 2026-12-23  
**Reviewed Module:** `backend/app/modules/artha_intel/`, `0008_artha_intel.py`, `apps/web/src/app/intel/page.tsx`

## Verified Controls
1. **Cross-User Isolation**: `list_intel_findings`, `get_finding_detail`, `get_entity_intel`, `get_transaction_intel`, and `run_intel_analysis` enforce `owner_user_id == actor.id` for non-analyst users; cross-user access returns `403 FORBIDDEN`.
2. **RBAC on Lead Review**: `POST /v1/intel/findings/{id}/review` requires `analyst` or `admin` (`require_roles`).
3. **Link Target Ownership**: Linking an `Alert` or `InvestigationCase` validates that the target belongs to the finding's `owner_user_id` (`422 INVALID_LINK_TARGET` otherwise).
4. **Bounded Execution**: `window_days` (1–365) and `max_transactions` (1–5000) prevent unbounded query exhaustion.
5. **Idempotency & No Exposure Double-Counting**: `uq_intel_finding_owner_fingerprint` prevents duplicate findings; exposure sums over deduplicated `transaction_id` sets.
6. **Append-Only Review Audit**: `intel_review_events` + `audit_events` record all analyst triage actions without mutating historical events.
