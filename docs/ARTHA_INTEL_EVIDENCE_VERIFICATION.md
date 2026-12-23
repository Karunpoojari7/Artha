# ARTHA INTEL Evidence-Backed Verification (Milestone 14.1)

**Implementation:** `transition_indicator_lifecycle()` in `backend/app/modules/artha_intel/context_service.py`

---

## 1. Verification Requirements

- Transitions to `VERIFIED`, `REJECTED`, or `EXPIRED` require a documented `reason` (`>= 5` characters; `422 VERIFICATION_REASON_REQUIRED`).
- Transitions to `VERIFIED` additionally require supporting evidence (`supporting_evidence_ids`, `linked_evidence_id`, `linked_case_id`, `linked_alert_id`, or explicit corroboration `basis`; `422 VERIFICATION_BASIS_REQUIRED`).
- Every transition appends `{reviewer_id, reviewer_email, reviewed_at, previous_status, new_status, reason, basis, supporting_evidence_ids}` to `provenance_json["verification_history"]` and creates an `IntelIndicatorEvent` + `AuditEvent`.
- Analyst verification confirms investigative review basis only; it does not constitute proof of criminal activity.
