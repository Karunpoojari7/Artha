# ARTHA Detection Regression Comparison (Milestone 13 vs. 13.1)

| Evaluation Set | Txs | TP | FP | TN | FN | Precision | Recall | F1 |
|---|---|---|---|---|---|---|---|---|
| Milestone 13 Initial Pilot (`datasets/pilot/`) | 45 | 16 | 0 | 22 | 7 | 1.000 | 0.696 | 0.821 |
| Milestone 13.1 Tuning Split (`pilot_expanded/tuning`) | 275 | 118 | 0 | 155 | 2 | 1.000 | 0.983 | 0.992 |
| Milestone 13.1 Holdout Split (`pilot_expanded/holdout`) | 275 | 118 | 0 | 155 | 2 | 1.000 | 0.983 | 0.992 |

No SENTINEL rules were altered; the higher F1 on the 550-tx expanded dataset reflects realistic longer history baselines (20–25 baseline txs per account) prior to burst onset.
