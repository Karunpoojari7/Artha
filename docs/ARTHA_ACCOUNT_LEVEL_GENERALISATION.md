# ARTHA Account-Level Generalisation Study (Milestone 13.3)

**Dataset:** `datasets/temporal_generalisation/` (165 synthetic transactions across 12 **account-disjoint** accounts)  
**Generator:** `scripts/generate_account_generalisation_datasets.py`

---

## 1. Account-Disjoint Splits (Zero Account Leakage)

- **Tuning (`55 txs`, `8 suspicious`, `47 benign`):** `TG-TUNE-BURST`, `TG-TUNE-PASS`, `TG-TUNE-ATO`, `TG-TUNE-BENIGN`
- **Validation (`55 txs`, `8 suspicious`, `47 benign`):** `TG-VAL-BURST`, `TG-VAL-PASS`, `TG-VAL-ATO`, `TG-VAL-BENIGN`
- **Final Holdout (`55 txs`, `8 suspicious`, `47 benign`):** `TG-HOLD-BURST`, `TG-HOLD-PASS`, `TG-HOLD-ATO`, `TG-HOLD-BENIGN`

---

## 2. Three-Stage Results on Final Holdout Split (`TG-HOLD-*`)

| Metric | Stage A (`immediate`) | Stage B (`evolving_15m`) | Stage C (`retrospective`) |
| --- | ---: | ---: | ---: |
| TP | 4 | 8 | 8 |
| FP | 0 | 0 | 0 |
| TN | 47 | 47 | 47 |
| FN | 4 | 0 | 0 |
| Precision | 1.0000 | 1.0000 | 1.0000 |
| Recall | 0.5000 | 1.0000 | 1.0000 |
| F1 | 0.6667 | 1.0000 | 1.0000 |
| Account Recall | 1.0000 | 1.0000 | 1.0000 |
| Avg Acct First-Det Delay (min) | 7.67 | 0.00 | 0.00 |
| Avg Tx Evidence Delay (min) | 0.00 | 4.38 | 25.12 |

*Note: Tuning and Validation splits produced matching metrics because the synthetic templates were mirrored cleanly across disjoint account histories. These results validate internal consistency on synthetic patterns and do **not** claim real-world generalisation.*
