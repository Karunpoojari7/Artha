# ARTHA INTEL — Research & Capability Gap Analysis

**Date:** 2026-12-23  
**Milestone:** 10 — ARTHA INTEL

## 1. Existing Module Inventory
1. **ARTHA GUARD**: Argon2id auth, JWT + rotating refresh tokens, RBAC (`customer`, `analyst`, `admin`), ownership checks, `audit_events`.
2. **ARTHA CONNECT**: Connections, scoped consents, CSV import, synthetic Indian UPI/banking generator, integer-paise `Transaction` records.
3. **ARTHA SENTINEL**: Per-transaction feature engineering, 10 deterministic rules, Isolation Forest anomaly scoring (`RiskAssessment`).
4. **ARTHA TRACE**: Entity resolution, NetworkX `MultiDiGraph` (`TraceGraphBuild`, `TraceEntity`, `TraceRelationship`), bounded forward/backward path tracing.
5. **ARTHA ALERT**: Alert ingestion, 24h transaction correlation, `NEW -> RESOLVED/DISMISSED` lifecycle, comments, notifications.
6. **ARTHA RESPONSE**: Investigation cases, SHA-256 evidence vault, append-only custody, timeline, findings, 1930 report.

## 2. Capability Matrix: Existing vs. Proposed ARTHA INTEL

| Capability | Existing Coverage | Gap Identified | ARTHA INTEL Addition |
|---|---|---|---|
| **Multi-Pattern Portfolio Detection** | SENTINEL scores single transactions | No cross-account structuring, dormant-to-active, or layered transfer detectors | 12 bounded, explainable pattern detectors (`INTEL-PAT-01`..`12`) |
| **Cross-Module Correlation** | ALERT correlates by shared `transaction_id` | No unified correlation across SENTINEL + TRACE + ALERT + RESPONSE | Correlation engine deduplicating exposure by unique `transaction_id` |
| **Temporal & Network Concentration** | TRACE builds static/latest snapshot graph | No concentration share, temporal burst, or hypothesis tiering | Graph intelligence separating `OBSERVED`, `INFERRED`, and `HYPOTHESIS` |
| **Intelligence Prioritization** | SENTINEL `score` (transaction risk) | No portfolio-level investigative lead prioritization | Transparent `intel-score-v1.0` breakdown separate from SENTINEL |
| **Analyst Lead Feedback** | Case findings & alert comments | No finding-level `RELEVANT` / `NOT_RELEVANT` triage or lead-to-case linking | `intel_review_events` + alert/case linking with full audit trail |
