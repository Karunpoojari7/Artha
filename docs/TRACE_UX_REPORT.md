# ARTHA TRACE UX & Graph Investigation Report

**Components:** `apps/web/src/components/TraceGraphSvg.tsx`, `apps/web/src/app/trace/page.tsx`  
**Backend APIs:** `/v1/trace/graph/build`, `/v1/trace/graph/nodes`, `/v1/trace/graph/edges`, `/v1/trace/entities/search`, `/v1/trace/entities/{id}/relationships`, `/v1/trace/forward`, `/v1/trace/backward`, `/v1/trace/analysis/clusters`, `/v1/trace/evidence/{transaction_id}`, `/v1/intel/trace/context`

---

## 1. Implemented Capabilities

- **Interactive SVG Relationship Graph (`TraceGraphSvg.tsx`):**
  - Displays Account, Counterparty, Beneficiary, and Merchant nodes with directional edges and INR amount labels.
  - **Zoom Controls:** Zoom In / Zoom Out / Reset (`75%`–`200%`).
  - **Graph Filters:** Filter by Node Type (`ALL`, `ACCOUNT`, `COUNTERPARTY`, `BENEFICIARY`, `MERCHANT`) and Edge Provenance (`All Edges`, `Observed Only`, `Inferred Only`).
- **Entity Search & Direct Relationship Inspection (`trace/page.tsx`):**
  - Search entities via `GET /trace/entities/search?q=...`.
  - Clicking or searching a node loads direct relationships via `GET /trace/entities/{id}/relationships` showing `Observed` vs `Inferred` status and INR totals.
- **Bounded Money-Trail Tracing & Cluster Signals:**
  - Forward and backward tracing (`/trace/forward`, `/trace/backward`) with configurable `max_hops` (`1`–`6`).
  - Cluster signals (`/trace/analysis/clusters`): bounded cycles, potential pass-through accounts, and shared counterparties.
  - Transaction evidence lookup (`/trace/evidence/{transaction_id}`) displaying linked entities and SENTINEL assessment counts.
- **Epistemic Separation:** Observed transaction relationships are rendered with solid edges; inferred intelligence links are rendered with dashed amber edges and accompanied by an explicit non-accusatory disclaimer.
