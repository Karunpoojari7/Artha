# ARTHA Platform — Cross-Module Integration Security

## 1. Verified Boundaries (`tests/integration/test_artha_end_to_end.py`)
- **Cross-User Isolation:** User A receives `403 FORBIDDEN` when attempting to read User B's transactions, SENTINEL assessments, TRACE evidence, ALERT records, or RESPONSE cases/evidence.
- **Role-Based Access Control:** `customer` accounts receive `403 FORBIDDEN` on ML model training, alert escalation, and evidence custody transfers.
- **Consent & Connection Lifecycle:** Revoking consent blocks subsequent CSV imports (`403 CONSENT_REVOKED`); disconnecting a financial connection removes its transactions from TRACE graph rebuilds.
- **Correlation Auditability:** A single `X-Correlation-ID` traces across all 15+ audit events from registration through report generation.

## 2. PostgreSQL Verification Blocker
- Docker Desktop daemon is not running on this host (`open //./pipe/dockerDesktopLinuxEngine: The system cannot find the file specified.`). Live PostgreSQL migration, concurrency, and test execution remain **pending** until Docker Desktop is started.
