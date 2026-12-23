# ARTHA Pilot SENTINEL Evaluation (Milestone 19)

**Dataset:** `datasets/pilot_m19/` (10 synthetic scenarios, 10 accounts, 108 transactions: 16 suspicious, 92 benign)  
**Note:** `heuristic_index` is an advisory triage index (0–100), not a calibrated fraud probability.

## 1. Three-Stage Performance (`threshold = 35.00`)

| Stage | TP / FP / TN / FN | Precision | Recall | F1 | FPR / FNR | Acct Precision / Recall | Avg Acct First-Det Delay |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **Immediate** | `14 / 0 / 92 / 2` | `1.0000` | `0.8750` | `0.9333` | `0.0000 / 0.1250` | `1.0000 / 1.0000` | `0.88 min` |
| **Evolving (15m)** | `16 / 2 / 90 / 0` | `0.8889` | `1.0000` | `0.9412` | `0.0217 / 0.0000` | `1.0000 / 1.0000` | `0.00 min` |
| **Retrospective** | `16 / 2 / 90 / 0` | `0.8889` | `1.0000` | `0.9412` | `0.0217 / 0.0000` | `1.0000 / 1.0000` | `0.00 min` |

*Note: Both Evolving/Retrospective tx-level FPs occur on the 2 benign victim `credit` inflows in `M19-S01` due to `VEL-001` firing on the 3-tx 9-minute burst; account-level precision remains `1.0000`.*

## 2. Evolving (`15m`) Threshold Sensitivity

| Threshold | TP | FP | TN | FN | Precision | Recall | F1 |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `25` | 16 | 3 | 89 | 0 | 0.8421 | 1.0000 | 0.9143 |
| `30` | 16 | 2 | 90 | 0 | 0.8889 | 1.0000 | 0.9412 |
| `35` | 16 | 2 | 90 | 0 | 0.8889 | 1.0000 | 0.9412 |
| `45` | 12 | 2 | 90 | 4 | 0.8571 | 0.7500 | 0.8000 |
| `55` | 7 | 0 | 92 | 9 | 1.0000 | 0.4375 | 0.6087 |
