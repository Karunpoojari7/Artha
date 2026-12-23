# ARTHA TRACE — Network Analysis

## 1. Algorithms (`intelligence/trace_graph.py`)
- **Shared Counterparties:** Identifies counterparties/merchants linked to 2+ distinct user-owned accounts.
- **High-Connectivity Entities:** Identifies entities with `>= 3` distinct neighbors.
- **Potential Pass-Through Accounts:** Detects inflows followed within 30 minutes by `>= 70%` outflows (labeled as investigative leads only, never mule-account determinations).
- **Bounded Cycles:** Uses `nx.simple_cycles(..., length_bound=4)` capped at 25 cycles.
- **Connected Components:** Uses `nx.weakly_connected_components`.
- **SENTINEL Correlation:** Attaches read-only `RiskAssessment` references without recalculating or mutating SENTINEL records.
