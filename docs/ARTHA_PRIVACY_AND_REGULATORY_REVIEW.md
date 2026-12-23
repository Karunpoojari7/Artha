# ARTHA Privacy & India Regulatory Review

> **Disclaimer:** This document is an engineering readiness review, **not** legal advice, regulatory approval, or compliance certification. Formal legal counsel review is required before processing live customer data.

## 1. Digital Personal Data Protection Act (DPDPA), 2023 (India)
- **Applicable Legal Requirements (when processing personal data)**:
  - **Consent & Purpose Limitation**: Implemented in `ARTHA CONNECT` (`consents`, `consent_events`, `scope` verification, immediate revocation blocking ingestion).
  - **Data Principal Rights**: `DELETE /v1/users/me` marks `deletion_requested` (`artha_guard`), while preserving immutable audit/investigation obligations where legally required.
  - **Security Safeguards**: Argon2id hashing, TLS in staging/prod, access controls, and PII log redaction.
- **Requires Legal Review**: Retention schedules vs. financial-crime investigation exemptions and Data Fiduciary/Processor notices.

## 2. RBI & Financial Sector Considerations
- **Potentially Applicable (if deployed by an RBI-regulated entity or Account Aggregator)**:
  - Data localization in India, bank-grade encryption at rest, and strict consent artefact alignment (ReBIT AA specs if live AA integration is added later).
  - Currently ARTHA uses **synthetic/CSV data only** and claims no live bank/AA integration.

## 3. CERT-In Directions (2022)
- **Good-Practice & Potentially Applicable**:
  - Synchronized UTC/IST timestamps (`occurred_at`, `created_at`), 180-day+ log retention target, and `audit_events` for incident reconstruction.
  - Formal 6-hour cyber-incident reporting SOP requires institutional operations governance.
