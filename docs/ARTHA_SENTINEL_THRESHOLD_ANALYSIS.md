# ARTHA SENTINEL — Threshold Sensitivity & Holdout Analysis

> **Notice:** `heuristic_index` is an advisory indicator, not a fraud probability. Synthetic results do not claim real-world accuracy.

## 1. Tuning Split Threshold Sensitivity (275 Txs)
| Threshold | TP | FP | TN | FN | Precision | Recall | F1 | FPR | FNR |
|---|---|---|---|---|---|---|---|---|---|
| 25 | 120 | 3 | 152 | 0 | 0.976 | 1.000 | 0.988 | 0.019 | 0.000 |
| 30 | 120 | 3 | 152 | 0 | 0.976 | 1.000 | 0.988 | 0.019 | 0.000 |
| **35 (Selected)** | **118** | **0** | **155** | **2** | **1.000** | **0.983** | **0.992** | **0.000** | **0.017** |
| 45 | 118 | 0 | 155 | 2 | 1.000 | 0.983 | 0.992 | 0.000 | 0.017 |
| 55 | 111 | 0 | 155 | 9 | 1.000 | 0.925 | 0.961 | 0.000 | 0.075 |

## 2. Independent Holdout Results (275 Txs at Threshold=35)
- **Overall**: `TP=118, FP=0, TN=155, FN=2, P=1.000, R=0.983, F1=0.992, FPR=0.000, FNR=0.017`
- **Per-Scenario**: A (`0.983` F1), B (`0.986` F1), C (`1.000` F1), D (`1.000` F1), E (`1.000` F1, `0` FP).
- **Holdout Rule Firing Counts**: `TIME-001` (123), `VEL-001` (112), `VEL-002` (104), `VAL-002` (103), `CP-002` (99), `FM-002` (50), `VAL-001` (27), `CP-003` (23), `FM-001` (14), `CP-001` (7).
