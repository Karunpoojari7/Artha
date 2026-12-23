# ARTHA SENTINEL — Detection Rules Catalog (`rules-0.1.0`)

| Rule ID | Version | Category | Trigger Condition | Severity |
|---|---|---|---|---|
| `VEL-001` | `1.0` | `velocity` | `tx_count_15m >= 3` | `high` |
| `VEL-002` | `1.0` | `velocity` | `tx_count_1h >= 5` | `medium` |
| `VAL-001` | `1.0` | `value` | Debit `amount_minor >= 5,000,000` (₹50,000) | `medium` |
| `VAL-002` | `1.0` | `value` | `has_sufficient_history` (`>= 5`) and `amount_to_median_ratio >= 3.0` | `high` |
| `CP-001` | `1.0` | `counterparty` | First-seen counterparty debit `>= 1,000,000` paise (₹10,000) | `medium` |
| `CP-002` | `1.0` | `counterparty` | `>= 2` transfers within 24h to counterparty not seen before 24h ago | `high` |
| `CP-003` | `1.0` | `counterparty` | `has_sufficient_history` and `top_counterparty_share_7d >= 0.70` | `low` |
| `FM-001` | `1.0` | `fund_movement` | Debit `>= 70%` of inflow received within prior 30 minutes | `high` |
| `FM-002` | `1.0` | `fund_movement` | `tx_count_24h >= 3` and 24h outflow `>= 90%` of 24h inflow | `medium` |
| `TIME-001` | `1.0` | `behavioral_time` | `00:00–04:59 IST` and `amount_minor >= 500,000` paise (₹5,000) | `low` |

## Limitations & False-Positive Considerations
- Thresholds are configurable via `thresholds_override` without modifying rule logic, but static rupee thresholds (`VAL-001`, `CP-001`, `TIME-001`) may flag legitimate high-value or late-night activity for affluent or shift-working users.
- Correlated rules within the same category (`VEL-001` + `VEL-002`, `FM-001` + `FM-002`) are dampened (`max + 0.5 * sum(rest)`) during score aggregation so they do not inflate scores at 100% independent weight.
