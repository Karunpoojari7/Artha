# ARTHA Zero-Downtime Shadow Kit — Data Governance

## 1. Authorization & Legal Basis
- Every evaluation requires an active, unexpired `ApprovalRecord` (`organization_id`, `evaluation_id`, `purpose`, `approved_scope`, `approval_ref`, `status`, `effective_at`, `expires_at`, `retention_deadline`, `authorized_operator`).
- Missing, revoked, pending, or expired approvals fail closed with `CONSENT_REQUIRED_OR_REVOKED` (`403`).
- **Legal Notice:** Organisational approval does not automatically substitute for customer consent or statutory lawful basis; the bank and its legal/compliance advisers remain responsible for applicable regulatory and DPDP obligations.

## 2. PII Minimization & Retention
- Names, phone numbers, email addresses, and raw account numbers are never stored in `evidence_bundle.jsonl`, `executive_summary.json`, or `bank_pilot_brief.md`.
- `app/privacy/retention.py` supports retention-deadline checks (`SHADOW_RETENTION_DAYS=14`) and safe directory purging inside `output/`.

## 3. Non-Fraud & Non-Safety Framing
- Behavioural anomalies are statistical deviations from personal baselines and **never** represent confirmed fraud.
- `NORMAL` is **never** guaranteed safe, and accuracy is never claimed without ground-truth labels.
