# ARTHA TRACE Validation Report

Validated across all 5 synthetic pilot scenarios in `tests/test_pilot_simulation.py`:
- Graph builds (`POST /v1/trace/graph/build`) succeeded for every scenario with non-empty `ACCOUNT` and `COUNTERPARTY`/`MERCHANT` nodes.
- Every edge preserved `supporting_tx_ids` / `transaction_count >= 1` provenance back to CONNECT transactions.
- Bounded forward and backward traces (`max_hops=3`) completed cleanly without unbounded traversal.
- Graph connections are presented strictly as investigative leads, not proof of criminal activity or physical continuity of funds.
