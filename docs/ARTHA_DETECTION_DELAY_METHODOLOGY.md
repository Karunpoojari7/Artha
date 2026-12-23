# ARTHA Detection Delay Methodology (Milestone 13.3)

**Implementation:** `scripts/run_three_stage_temporal_eval.py`

---

## 1. Definitions

1. **Detection Delay vs. Processing Latency:**
   - **Processing latency** is compute/API execution time (milliseconds).
   - **Detection delay** is **event-time** elapsed between when suspicious activity occurred and when sufficient financial evidence became available to cross `heuristic_index >= 35.00`.
2. **Two Complementary Metrics Reported:**
   - **Account First-Detection Delay (`avg_acct_first_det_delay_min`):** For each suspicious account, $(t_{\text{first\_detected\_susp\_tx}} - t_{\text{first\_susp\_tx}})$ averaged over **detected suspicious accounts** (here 5/5 accounts). In `datasets/temporal_challenge/`, this drops from `33.00 min` (Immediate) to `30.00 min` (Evolving/Retrospective) because burst-onset accounts are flagged at $t_0$ once burst evidence arrives (while `TC-ACC-05`'s 2-hour-spaced structuring still waits 120 min for tranche 2).
   - **Transaction Evidence Availability Delay (`avg_tx_evidence_delay_min`):** For each **detected suspicious transaction** (TP), $(t_{\text{evidence\_available}} - t_{\text{tx}})$, where $t_{\text{evidence\_available}}$ is `t_tx` for Immediate (`0.00 min`), the latest observed peer timestamp $\le t_{\text{tx}} + \Delta$ for Evolving (`4.25 min` at 15m, `7.50 min` at 60m), and the account window end for Retrospective (`238.75 min`).
3. **No Future-Timestamp Distortion:** Immediate detection never uses future timestamps; Evolving only counts evidence at or before `evaluation_as_of`.
