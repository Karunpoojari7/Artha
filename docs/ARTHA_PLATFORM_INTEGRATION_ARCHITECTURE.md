# ARTHA Platform — Integration Architecture

## 1. End-to-End Traceability Chain
`User` (`GUARD`) → `FinancialConnection` + `Consent` (`CONNECT`) → `Transaction` (`CONNECT`) → `RiskAssessment` (`SENTINEL`) → `TraceEntity` / `TraceRelationship` (`TRACE`) → `Alert` (`ALERT`) → `InvestigationCase` → `CaseEvidence` + `EvidenceCustodyEvent` → `Report` (`RESPONSE`).

## 2. Synchronous Integration & Transaction Boundaries
- Each API request runs within a request-scoped SQLAlchemy `Session` (`get_db`), with atomic compare-and-swap updates on alert/case state transitions and per-row savepoints on CSV batch ingestion.
- No distributed two-phase commit is claimed across external systems; all 6 implemented backend modules share the modular FastAPI monolith (`ADR-001`) and primary relational database (`ADR-002`).

## 3. Observability & Correlation
- Every HTTP request accepts or generates `X-Correlation-ID`, propagating it into structured JSON logs (with PII/secret redaction) and `audit_events` / `evidence_custody_events`.
- `/v1/health` (liveness) and `/v1/health/ready` (DB connectivity without credential leakage) provide operational health checks.
