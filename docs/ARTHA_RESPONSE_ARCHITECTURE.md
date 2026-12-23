# ARTHA RESPONSE — Architecture

**Status:** Implemented (Case Management, Evidence Vault, Chain of Custody & Reporting)

## 1. Separation of Concepts
- **Alert:** Operational detection record (`ARTHA ALERT`).
- **Case:** Managed investigation (`investigation_cases`) linked to 0..N alerts via `case_alerts` (`UNIQUE(case_id, alert_id)`).
- **Evidence:** Uploaded files (`case_evidence` stored outside web root with SHA-256) or cross-module references (`ARTHA_CONNECT`, `ARTHA_SENTINEL`, `ARTHA_TRACE`, `ARTHA_ALERT`).
- **Finding & Conclusion:** Investigator observations (`case_findings`) requiring supporting evidence, and non-accusatory case conclusions (`suspicious_activity_identified`, `insufficient_evidence`, `false_positive`, `no_suspicious_activity_established`, `further_investigation_required`).

## 2. Lifecycle State Machine
`OPEN` -> `ASSIGNED` / `IN_PROGRESS` / `ESCALATED` -> `PENDING_REVIEW` -> `RESOLVED` / `CLOSED` -> `REOPENED`, enforced via atomic compare-and-swap (`409 CONCURRENT_CASE_CONFLICT` on races).
