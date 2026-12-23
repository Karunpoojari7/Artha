# ARTHA End-to-End Investigation Workflow (Milestone 17)

1. **Authenticate (`GUARD`):** Analyst signs in at `/login` (in-memory access token + HttpOnly refresh cookie; zero `localStorage`/`sessionStorage` token persistence).
2. **Ingest (`CONNECT`):** Create synthetic connection, grant `ingest` consent, preview/commit CSV statement, or generate synthetic Indian payment transactions.
3. **Assess (`SENTINEL`):** Trigger immediate/evolving/retrospective heuristic risk assessments and inspect rule rationales.
4. **Trace (`TRACE`):** Build user-scoped graph, inspect nodes/edges, run forward/backward hop tracing, and review cluster/cycle & contextual intelligence edges separately.
5. **Triage (`ALERT`) & Enrich (`INTEL`):** Acknowledge/escalate/resolve alerts, compare multi-provider threat/infra intelligence, and verify indicators with documented evidence/basis.
6. **Investigate (`RESPONSE`):** Create case, upload evidence (`AES-256-GCM` + `SHA-256` + custody events), record findings, and generate investigation report.
