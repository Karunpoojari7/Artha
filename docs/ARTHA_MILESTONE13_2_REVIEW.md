# ARTHA Milestone 13.2 Review — Temporal Detection, Generalisation & Investigation Intelligence

**Commit Target:** `feat(sentinel): add temporal detection and investigation intelligence`  
**Branch:** `main` (following `1782b80`)

---

## 1. Summary of Deliverables

1. **Three-Stage Temporal Detection (`intelligence/features.py`, `backend/app/modules/artha_sentinel/`):**
   - Stage A (`immediate`): strict causal prefix $t \le t_{\text{target}}$, preserving Milestone 13.1 baseline metrics (`TP=118, FP=0, TN=155, FN=2, F1=0.992`).
   - Stage B (`evolving`, `POST /v1/risk/assess/evolving`): forward-windowed burst/structuring evaluation up to `evaluation_as_of`.
   - Stage C (`retrospective`, `POST /v1/risk/assess/retrospective`): full-history investigator re-evaluation tagged `[RETROSPECTIVE]`, creating an append-only `RiskAssessment` linked to the original immediate assessment without overwriting historical records.
2. **Event-Time Sequencing Hardening (`intelligence/features.py`):**
   - Non-UTC aware datetimes properly normalized via `dt.astimezone(UTC)` before `+05:30` IST conversion.
   - Deterministic `(occurred_at_utc, str(id))` sorting for identical timestamps and out-of-order ingestion.
3. **Independent Temporal Challenge Dataset (`datasets/temporal_challenge/`):**
   - 70 synthetic transactions across 5 accounts (`TC-ACC-01`..`TC-ACC-05`): Immediate `F1=0.8182` (`TP=9, FP=0, FN=4`) vs. Retrospective `F1=0.9600` (`TP=12, FP=0, FN=1`), with `0` false alerts across 57 benign transactions.
4. **10-Rule Ablation & ALERT/TRACE Validation:**
   - Leave-one-out ablation across all 10 rules documented in `docs/ARTHA_RULE_ABLATION_ANALYSIS.md`.
   - ALERT deduplication/state-machine/dismissal preservation and TRACE forward/backward trails verified in `tests/test_temporal_detection_and_ablation.py`.

---

## 2. Infrastructure Honesty Statement

- Backend tests ran on **SQLite**; **PostgreSQL 16** tests (`tests/test_postgresql_readiness.py`) remain skipped because Docker Desktop (`com.docker.service`) is stopped on this host.
- Mobile tests (`flutter analyze`, `flutter test`) passed; Android APK compilation remains pending Android SDK installation on this host.
