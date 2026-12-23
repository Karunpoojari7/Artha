# ARTHA INTEL — TRACE Integration (Milestone 14)

**Endpoints:** `POST /v1/intel/relationships`, `GET /v1/intel/trace/context`

---

## 1. Contextual Relationship Enrichment

- Supports `ACCOUNT_TO_COUNTERPARTY`, `COUNTERPARTY_TO_DOMAIN`, `DOMAIN_TO_IP`, `IP_TO_HOSTING_ASN`, `CROSS_CASE_ASSOCIATION`, and `SHARED_INFRASTRUCTURE`.
- Every relationship records `source_name`, `provenance_ref`, `verification_status`, `classification` (`observed` vs `inferred`), and `observed_at`.
- **Epistemic Separation:** `GET /v1/intel/trace/context` explicitly tags `relationship_category="contextual_intelligence"` and includes the caveat that shared IP, domain, or hosting infrastructure does not prove common ownership or criminal activity.
