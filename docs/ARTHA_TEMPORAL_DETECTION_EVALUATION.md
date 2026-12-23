# ARTHA Temporal Detection Evaluation (Milestone 13.2)

**Dataset:** `datasets/temporal_challenge/` (`transactions.csv`, `ground_truth_labels.json`)  
**Scope:** 70 synthetic transactions across 5 independent accounts (`TC-ACC-01` .. `TC-ACC-05`): 13 suspicious (including 3 burst-onset transactions) and 57 benign (including legitimate high-frequency retail, shared beneficiaries, and mixed normal+suspicious account activity).  
**Threshold:** `heuristic_index >= 35.00` (baseline preserved; not a fraud probability).

---

## 1. Baseline Preservation (Milestone 13.1 Holdout)

- Baseline rules (`rules-0.1.0`), feature schema (`feat-0.1.0`), and threshold (`35.00`) remain unchanged.
- Verified by `tests/test_sentinel_hardening_eval.py`: `TP=118, FP=0, TN=155, FN=2, Precision=1.000, Recall=0.983, F1=0.992` on the 275-transaction Milestone 13.1 holdout split.

---

## 2. Independent Temporal Challenge Results (Immediate vs. Retrospective)

| Metric | Stage A — Immediate | Stage C — Retrospective |
| --- | ---: | ---: |
| True Positives (TP) | 9 | 12 |
| False Positives (FP) | 0 | 0 |
| True Negatives (TN) | 57 | 57 |
| False Negatives (FN) | 4 | 1 |
| Precision | 1.0000 | 1.0000 |
| Recall | 0.6923 | 0.9231 |
| F1 | 0.8182 | 0.9600 |
| Account-Level Recall | 1.0000 (5/5 accounts) | 1.0000 (5/5 accounts) |
| False Alerts / Account | 0.0000 | 0.0000 |
| False Alerts / 1,000 Txs | 0.0000 | 0.0000 |
| Avg Detection Delay (min) | 33.00 | 30.00 |

### Interpretation
- **Immediate stage (`Stage A`)** preserves strict causal integrity (`t <= t_target`) and incurs `0` false positives on legitimate high-frequency retail and shared-beneficiary accounts (`TC-ACC-03`). Its 4 false negatives consist of the 3 burst-onset transactions (which only appear as single first-seen debits at $t_0$) plus 1 early distributed structuring tranche (`TC-ACC-05`).
- **Retrospective / Evolving stage (`Stage B / C`)** observes follow-on burst activity within `[t_0, t_0 + 15m/1h/24h]` without mutating the original immediate assessment, lifting recall from `0.6923` to `0.9231` (`F1: 0.8182 -> 0.9600`).
- **Remaining Retrospective FN (1):** The first tranche of `TC-ACC-05`'s multi-hour distributed structuring (`₹12,000` at $t_0$, with follow-ons at `+2h` and `+4h`) triggers `CP-001` (`15.00`) + `CP-002` (`18.00`) = `33.00 < 35.00`, while tranches 2 and 3 score `>= 35.00` (account-level detection still `100%`).
