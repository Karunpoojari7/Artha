# ARTHA TRACE — Architecture

**Graph Version:** `trace-0.1.0`  
**Status:** Implemented (PostgreSQL durable entities/relationships + NetworkX in-memory analysis)

## 1. Purpose
ARTHA TRACE reconstructs authorized financial relationships and bounded money-trail sequences across accounts, counterparties, and merchants to surface investigative leads.

## 2. Technology Alignment (`ADR-007`)
- **Durable Storage:** PostgreSQL (`trace_graph_builds`, `trace_entities`, `trace_relationships`, `trace_entity_evidence`) referencing immutable CONNECT `transactions` and read-only SENTINEL `risk_assessments`.
- **Graph Analytics:** `NetworkX` (`MultiDiGraph`) scoped strictly to a single authenticated user's active connections. Neo4j remains deferred per `ADR-007`.

## 3. Security & Isolation
- Graphs are built per `user_id` from `FinancialConnection.status == "active"` records only.
- Disconnected connections and their orphaned `TraceEntity` / `TraceEntityEvidence` records are purged on graph rebuild, and failed rebuilds roll back atomically to preserve the prior graph state.
- All endpoints enforce ARTHA GUARD authentication, `enforce_ownership`, bounded traversal (`max_hops <= 5`, `max_paths <= 50`), and audit logging.
