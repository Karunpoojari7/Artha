# ARTHA TRACE Interactive Visualization (Milestone 17)

**Components:** `apps/web/src/components/TraceGraphSvg.tsx` & `apps/web/src/app/trace/page.tsx`

---

## 1. Capabilities & Guardrails

- **Bounded Graph Queries:** Loads capped node (`limit=24`) and edge (`limit=40`) subsets to prevent unbounded graph rendering.
- **Interactive Selection & Tracing:** Clicking a node selects it for `Trace Forward` or `Trace Backward` with configurable hop depth (`1`–`5`).
- **Cluster & Cycle Signals:** Queries `/trace/analysis/clusters` to display `bounded_cycles`, `potential_pass_through_accounts`, and `shared_counterparties`.
- **Epistemic Separation:** Contextual intelligence edges (`/intel/trace/context`) are rendered in a separate panel with an explicit caveat that shared infrastructure does not prove common ownership.
