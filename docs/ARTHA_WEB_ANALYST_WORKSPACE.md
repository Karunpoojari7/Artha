# ARTHA Enterprise Web Analyst Workspace (Milestone 17)

**Frontend Root:** `apps/web/src/app/` (Next.js 16.5.3, React, TypeScript, Tailwind CSS)

---

## 1. Workspace Modules

1. **Executive Overview (`/`):** Live alert metrics, critical/high alert counts, open investigations, unreviewed `NEW` INTEL indicator count, severity distribution, and case lifecycle breakdown.
2. **CONNECT (`/connect`):** Synthetic bank connection creation, consent granting/revocation, CSV preview/commit import, and synthetic transaction generation.
3. **Transactions (`/transactions`):** Normalized INR/paise transaction ledger, direction/search filtering, inline SENTINEL risk assessment trigger, and inferred INTEL transaction context panel.
4. **SENTINEL (`/sentinel`):** Deterministic rule catalog, heuristic index explanation, and role-gated (`analyst`/`admin`) Isolation Forest baseline training.
5. **TRACE (`/trace`):** Interactive SVG relationship graph (`TraceGraphSvg`), hop-depth control (`1`–`5`), forward/backward path reconstruction, cluster/cycle summary (`/trace/analysis/clusters`), and separate contextual intelligence edges (`/intel/trace/context`).
6. **Alerts (`/alerts`):** Severity/status/search filtering, lifecycle transitions (`NEW -> ACKNOWLEDGED -> IN_REVIEW -> ESCALATED / RESOLVED / DISMISSED`), comments/internal notes, and assignment.
7. **Investigations (`/cases`):** Case creation, timeline, evidence upload with SHA-256 & AES-256-GCM storage, findings, and investigation report preview.
8. **INTEL (`/intel`):** Pattern & network analysis, indicator search/submission, synthetic infra lookup, multi-source `Compare Sources` conflict detection, and evidence-backed verification lifecycle.
