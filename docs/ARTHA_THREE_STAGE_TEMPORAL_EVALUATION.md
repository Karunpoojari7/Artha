# ARTHA Three-Stage Temporal Evaluation (Milestone 13.3)

**Dataset:** `datasets/temporal_challenge/` (70 transactions across 5 accounts: 13 suspicious, 57 benign)  
**Threshold:** `heuristic_index >= 35.00` (baseline `rules-0.1.0` & `feat-0.1.0` preserved)

---

## 1. Stage Definitions

- **Stage A (`immediate`):** Evaluates strictly at `t_target` using only `occurred_at <= t_target` (excluding `target.id`).
- **Stage B (`evolving_15m` / `evolving_60m`):** Evaluates at `evaluation_as_of = t_target + 15m` (or `+60m`), observing only events that occurred on or before `evaluation_as_of`, while anchoring the account's prior baseline (`median_amount_minor`, `new_counterparty_flag`) to `t_target`.
- **Stage C (`retrospective`):** Evaluates over the complete available historical window, explicitly labeled `assessment_stage="retrospective"` and `is_retrospective=True`.

---

## 2. Three-Stage Metrics Comparison (`datasets/temporal_challenge/`)

| Metric | Stage A (`immediate`) | Stage B (`evolving_15m`) | Stage B (`evolving_60m`) | Stage C (`retrospective`) |
| --- | ---: | ---: | ---: | ---: |
| TP | 9 | 12 | 12 | 12 |
| FP | 0 | 0 | 0 | 0 |
| TN | 57 | 57 | 57 | 57 |
| FN | 4 | 1 | 1 | 1 |
| Precision | 1.0000 | 1.0000 | 1.0000 | 1.0000 |
| Recall | 0.6923 | 0.9231 | 0.9231 | 0.9231 |
| F1 | 0.8182 | 0.9600 | 0.9600 | 0.9600 |
| False-Positive Rate (FPR) | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| False-Negative Rate (FNR) | 0.3077 | 0.0769 | 0.0769 | 0.0769 |
| Account-Level Recall | 1.0000 | 1.0000 | 1.0000 | 1.0000 |
| Avg Acct First-Det Delay (min) | 33.00 | 30.00 | 30.00 | 30.00 |
| Avg Tx Evidence Delay (min) | 0.00 | 4.25 | 7.50 | 238.75 |

### Key Finding
The `+15m` Evolving stage (`evolving_15m`) already captures all three burst-onset transactions (`TP: 9 -> 12`, `F1: 0.8182 -> 0.9600`) with `0` false positives and an average per-transaction evidence availability delay of only `4.25` minutes.
