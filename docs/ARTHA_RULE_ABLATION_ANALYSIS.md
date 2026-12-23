# ARTHA SENTINEL Rule Contribution & Ablation Analysis (Milestone 13.2)

**Evaluation Corpus:** `datasets/temporal_challenge/` (70 transactions, 13 suspicious, 57 benign)  
**Evaluation Stage:** Retrospective (`Stage C`), threshold `35.00`, baseline `TP=12, FP=0, TN=57, FN=1, F1=0.9600`.

---

## 1. Per-Rule Hit & Contribution Summary

| Rule ID | Category | Total Hits | TP Hits | FP Hits | Role in Challenge Dataset |
| --- | --- | ---: | ---: | ---: | --- |
| `VEL-001` | velocity | 7 | 7 | 0 | Detects 3+ txs within 15m (critical for burst-onset & follow-on). |
| `VEL-002` | velocity | 5 | 5 | 0 | Detects 5+ txs within 1h (`TC-ACC-01` sustained burst). |
| `VAL-001` | value | 1 | 1 | 0 | Flags single debit >= ₹50,000 (`TC-ACC-02` delayed drain). |
| `VAL-002` | value | 8 | 7 | 1 | Personal median >= 3.0x; 1 benign hit did not exceed threshold `35`. |
| `CP-001` | counterparty | 5 | 5 | 0 | First-seen counterparty debit >= ₹10,000. |
| `CP-002` | counterparty | 11 | 11 | 0 | Repeated 24h transfers to newly introduced beneficiary. |
| `CP-003` | counterparty | 2 | 1 | 1 | 7d concentration >= 70%; low-weight (`8.00`) context signal. |
| `FM-001` | fund_movement | 1 | 1 | 0 | Rapid 30m pass-through >= 70% (`TC-ACC-02`). |
| `FM-002` | fund_movement | 3 | 2 | 1 | 24h outflow >= 90% of inflow across 3+ txs. |
| `TIME-001` | behavioral_time | 3 | 3 | 0 | Late-night IST (`00:00–04:59`) activity >= ₹5,000 (`TC-ACC-04`). |

---

## 2. Leave-One-Out Ablation Results

| Disabled Rule | TP | FP | FN | F1 | F1 Delta |
| --- | ---: | ---: | ---: | ---: | ---: |
| *(None — Full 10-Rule Set)* | 12 | 0 | 1 | 0.9600 | 0.0000 |
| `CP-002` | 7 | 0 | 6 | 0.7000 | **-0.2600** |
| `VEL-001` | 9 | 0 | 4 | 0.8182 | **-0.1418** |
| `VAL-002` | 9 | 0 | 4 | 0.8182 | **-0.1418** |
| `VEL-002` | 12 | 0 | 1 | 0.9600 | 0.0000 |
| `VAL-001` | 12 | 0 | 1 | 0.9600 | 0.0000 |
| `CP-001` | 12 | 0 | 1 | 0.9600 | 0.0000 |
| `CP-003` | 12 | 0 | 1 | 0.9600 | 0.0000 |
| `FM-001` | 12 | 0 | 1 | 0.9600 | 0.0000 |
| `FM-002` | 12 | 0 | 1 | 0.9600 | 0.0000 |
| `TIME-001` | 12 | 0 | 1 | 0.9600 | 0.0000 |

### Key Takeaways
1. **`CP-002`, `VEL-001`, and `VAL-002`** are the primary load-bearing rules on multi-transaction temporal bursts and structuring, each causing a `-0.1418` to `-0.2600` F1 drop when removed.
2. **Correlated redundancy works as designed:** Removing `FM-001` or `VAL-001` leaves `TP=12` because `TC-ACC-02` also triggers `VAL-002` + `CP-001` + `FM-002`, while `TIME-001` and `CP-003` act as corroborating low-weight contextual signals (`8.00`–`10.00`) rather than standalone alert triggers.
