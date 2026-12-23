# ARTHA Investigation Explanation Model (Milestone 13.2)

**Implementation:** `_build_explanation_details()` in `backend/app/modules/artha_sentinel/service.py`  
**Schema:** `RiskAssessmentDetailResponse.explanation_details` in `backend/app/modules/artha_sentinel/schemas.py`

---

## 1. Structured Explanation Fields

Every `RiskAssessment` created in Stage A (`immediate`), Stage B (`evolving`), or Stage C (`retrospective`) populates `explanation_details` (stored in `features_snapshot["explanation_details"]` and returned on `/v1/risk/assess*` and `/v1/risk/assessments/{id}`):

1. `what_happened` — Direction, amount in integer paise, transaction type, and counterparty.
2. `when_occurred_utc` & `when_occurred_ist` — Event occurrence timestamps in UTC and IST (`+05:30`).
3. `assessment_stage` & `is_retrospective` — Explicit stage marker (`"immediate"`, `"evolving"`, or `"retrospective"`).
4. `parent_immediate_assessment_id` — Links evolving/retrospective assessments back to the original immediate assessment without mutating it.
5. `heuristic_index` & `risk_level` — Advisory index (`0–100`, explicitly `score_type="heuristic_index"`, never fraud probability).
6. `rules_triggered` — List of rule IDs, versions, categories, severities, titles, and rationales.
7. `contributing_transaction_ids` — Deduplicated list of target and peer evidence transaction UUIDs.
8. `why_suspicious` — Human-readable synthesis of triggered rule rationales.
9. `recommended_additional_evidence` — Context-aware next investigative steps (beneficiary KYC verification, TRACE money-trail inspection, GUARD device/IP session audit).
