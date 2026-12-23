# ARTHA SENTINEL — False-Negative Investigation

## Missed Transactions on Holdout (2 / 120 Suspicious Txs)
1. **`HA_S_000` (`scenario_a_mule_activity`)**:
   - **Features/Rules Fired**: `VAL-002` + `TIME-001` -> `heuristic_index = 30.0` (`risk_level = "low"`).
   - **Root Cause**: It is the **first** transaction of the burst (`j=0`). Causal sliding-window rules (`VEL-001`, `VEL-002`, `CP-002`) strictly exclude future transactions to prevent data leakage, so they cannot fire until subsequent burst transactions arrive.
2. **`HB_S_000` (`scenario_b_layered_money_trail`)**:
   - **Features/Rules Fired**: `VAL-002` + `TIME-001` -> `heuristic_index = 30.0` (`risk_level = "low"`).
   - **Root Cause**: Same cold-start causal window boundary at burst onset (`j=0`).

## Recommendation
Keep `threshold=35` unchanged: lowering to `30` eliminates the 2 onset misses (`FN=0`) but introduces `3` false positives (`FPR=0.019`) on legitimate high-value transactions, whereas subsequent transactions in the same burst (`j>=1`) immediately cross `>=35` and trigger alerts.
