# ARTHA INTEL — ALERT & RESPONSE Integration (Milestone 14)

## 1. ALERT Enrichment
- `GET /v1/intel/alerts/{alert_id}/context`: Returns linked `IntelIndicator`s and related historical alerts (`auto_escalation_performed=false`).
- `POST /v1/intel/alerts/{alert_id}/acknowledge-context`: Records an analyst acknowledgement `AuditEvent` (`intel.alert_context_acknowledged`) while preserving the alert's lifecycle state and prior analyst decisions.
- Unverified external indicators never automatically escalate or close an alert.

## 2. RESPONSE Case Linkage
- `POST /v1/intel/indicators/{indicator_id}/link-case`: Links an indicator to an authorized `InvestigationCase`, appends an `IntelIndicatorEvent`, and logs an `AuditEvent`.
- `GET /v1/intel/cases/{case_id}/indicators`: Enforces case ownership/RBAC before returning case-linked indicators.
- Indicators are never automatically converted into confirmed `CaseFinding`s.
