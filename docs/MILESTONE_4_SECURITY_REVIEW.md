# ARTHA TRACE — Milestone 4 Security Review

- **Cross-User Isolation:** Verified via `test_trace_api_build_incremental_sentinel_and_isolation` that User B cannot view User A's graph, entity relationships, forward/backward traces, or transaction investigation evidence (`403 FORBIDDEN`).
- **Resource Exhaustion Controls:** Graph builds are capped at `10,000` transactions; traversals are capped at `max_hops <= 5`, `max_paths <= 50`, and `max_cycles <= 25`.
- **SENTINEL Immutability:** TRACE reads `RiskAssessment` records only and never modifies or recalculates historical assessments.
- **PostgreSQL Verification Status:** Pending live PostgreSQL execution (Docker Desktop daemon stopped on host; verified on isolated SQLite).
