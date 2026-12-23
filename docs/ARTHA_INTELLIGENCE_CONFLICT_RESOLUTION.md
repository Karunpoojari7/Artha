# ARTHA Intelligence Conflict Resolution (Milestone 15)

**Implementation:** `query_providers_and_correlate()` in `backend/app/modules/artha_intel/provider_service.py`

---

## 1. Methodology (No Naive Score Averaging)

1. **Stale / Expired Filtering:** Observations with `is_stale=True` (`expires_at < now`) are counted (`stale_observations_count`) and excluded from active confidence aggregation (`aggregated_confidence="stale_only"` if only stale data exists).
2. **Conflict Detection:** When active matched providers disagree on `confidence_level`, `conflict_detected=True`, `aggregated_confidence="contested"`, and `conflict_summary` directs analysts to manual corroboration.
3. **Reliability-Aware Corroboration:** When active providers agree, confidence is selected from the highest-reliability (`A_reliable` > `B_usually_reliable` > `C_fairly_reliable` > `D_not_usually_reliable`) corroborating source rather than averaging numeric scores.
