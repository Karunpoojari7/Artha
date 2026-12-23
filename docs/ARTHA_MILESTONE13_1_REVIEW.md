# ARTHA Milestone 13.1 — Review & Baseline Verification

**Date:** 2026-12-23  
**Baseline Commit:** `861c069`

- Verified all 5 Milestone 13 datasets (`datasets/pilot/`, 45 transactions) reproduce exact confusion matrices (`TP=16, FP=0, TN=22, FN=7, P=1.00, R=0.70, F1=0.82`).
- Expanded validation to **550 deterministic synthetic transactions** (`275` tuning + `275` holdout) via `scripts/generate_expanded_pilot_datasets.py` (`seed=20261223`), keeping ground-truth labels strictly isolated from SENTINEL inputs.
- Kept SENTINEL rules unchanged after verifying threshold `35` achieves optimal F1 (`0.992`) and `0` false positives on both tuning and holdout splits.
