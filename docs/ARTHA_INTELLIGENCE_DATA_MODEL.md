# ARTHA Intelligence Data Model (Milestone 14)

**Schema:** `backend/app/models/base.py` & `backend/alembic/versions/0009_artha_intel_context.py`

---

## 1. Core Tables

1. **`intel_indicators` (`IntelIndicator`):**
   - Supported `indicator_type`: `bank_account`, `counterparty`, `merchant`, `ip_address`, `domain`, `hosting_asn`, `device`, `phone`, `other`.
   - Stores canonical `indicator_value`, masked `protected_value` (e.g., `****3322` for `bank_account`, `987****10` for `phone`), and `fingerprint` (`SHA-256(type:lower_value)`) with `uq_intel_indicator_owner_fingerprint`.
   - Preserves `source_type`, `source_name`, `provenance_json`, `epistemic_class`, `confidence_level`, `verification_status`, `collected_at`, `first_observed_at`, `last_observed_at`, `expires_at`, `analyst_notes`, and optional links (`linked_alert_id`, `linked_case_id`, `linked_evidence_id`).
2. **`intel_context_relationships` (`IntelContextRelationship`):**
   - Supported `relationship_type`: `ACCOUNT_TO_COUNTERPARTY`, `COUNTERPARTY_TO_DOMAIN`, `DOMAIN_TO_IP`, `IP_TO_HOSTING_ASN`, `CROSS_CASE_ASSOCIATION`, `SHARED_INFRASTRUCTURE`.
   - Distinguishes `classification` (`observed` vs `inferred`), `source_name`, `provenance_ref`, `verification_status`, and optional `linked_transaction_id`, `linked_alert_id`, `linked_case_id`.
3. **`intel_indicator_events` (`IntelIndicatorEvent`):**
   - Append-only lifecycle & provenance audit log (`actor_id`, `action`, `previous_status`, `new_status`, `notes`, `created_at`).
