# Evidence & Audit Index

This index points institutional reviewers to the existing milestone security reviews, audit reports, and automated test suites across `docs/` and `tests/`.

> [!WARNING]
> **Verification Caveat:** Backend automated test results reported in milestone reviews were executed against **SQLite** because Docker Desktop (`com.docker.service`) and the Android SDK were unavailable on the development host. Live PostgreSQL 16 runtime verification and Android APK compilation remain open prerequisites.

---

## 1. Platform-Wide Security & Readiness Audits (`docs/`)

| Document | Scope |
| --- | --- |
| [`ARTHA_FULL_PLATFORM_SECURITY_AUDIT.md`](../../docs/ARTHA_FULL_PLATFORM_SECURITY_AUDIT.md) | Milestone 18 full-platform control summary |
| [`ARTHA_ENTERPRISE_THREAT_MODEL.md`](../../docs/ARTHA_ENTERPRISE_THREAT_MODEL.md) | Threat actors, attack surfaces, and mitigations |
| [`ARTHA_SECURITY_REMEDIATION_REGISTER.md`](../../docs/ARTHA_SECURITY_REMEDIATION_REGISTER.md) | Tracked findings (`M18-01`–`M18-03`) & residual risks |
| [`ARTHA_API_SECURITY_ASSESSMENT.md`](../../docs/ARTHA_API_SECURITY_ASSESSMENT.md) | API BOLA/BFLA, injection, rate-limit, and header assessment |
| [`ARTHA_CRYPTOGRAPHY_KEY_MANAGEMENT_AUDIT.md`](../../docs/ARTHA_CRYPTOGRAPHY_KEY_MANAGEMENT_AUDIT.md) | Cryptography & KMS gap audit |
| [`ARTHA_FINANCIAL_DATA_PRIVACY_ASSESSMENT.md`](../../docs/ARTHA_FINANCIAL_DATA_PRIVACY_ASSESSMENT.md) | Consent, minimization, masking, and retention assessment |
| [`ARTHA_SUPPLY_CHAIN_SECURITY_REPORT.md`](../../docs/ARTHA_SUPPLY_CHAIN_SECURITY_REPORT.md) | Dependency & container supply-chain review |
| [`ARTHA_INSTITUTIONAL_PILOT_READINESS.md`](../../docs/ARTHA_INSTITUTIONAL_PILOT_READINESS.md) | Milestone 19 institutional pilot readiness summary |

## 2. Module-Specific Security Reviews (`docs/`)

| Module | Review Document |
| --- | --- |
| **CONNECT** | [`MILESTONE_2_SECURITY_REVIEW.md`](../../docs/MILESTONE_2_SECURITY_REVIEW.md) |
| **SENTINEL** | [`MILESTONE_3_SECURITY_AND_MODEL_REVIEW.md`](../../docs/MILESTONE_3_SECURITY_AND_MODEL_REVIEW.md) |
| **TRACE** | [`MILESTONE_4_SECURITY_REVIEW.md`](../../docs/MILESTONE_4_SECURITY_REVIEW.md) |
| **ALERT** | [`ARTHA_ALERT_SECURITY_REVIEW.md`](../../docs/ARTHA_ALERT_SECURITY_REVIEW.md) |
| **RESPONSE** | [`ARTHA_RESPONSE_SECURITY_REVIEW.md`](../../docs/ARTHA_RESPONSE_SECURITY_REVIEW.md) |
| **INTEL** | [`ARTHA_INTEL_SECURITY_REVIEW.md`](../../docs/ARTHA_INTEL_SECURITY_REVIEW.md) |
| **Web Console** | [`ARTHA_WEB_CONSOLE_SECURITY.md`](../../docs/ARTHA_WEB_CONSOLE_SECURITY.md) |
| **Mobile App** | [`ARTHA_MOBILE_SECURITY.md`](../../docs/ARTHA_MOBILE_SECURITY.md) |

## 3. Automated Security Test Suites (`tests/`)

| Test File | Focus |
| --- | --- |
| [`test_artha_guard.py`](../../tests/test_artha_guard.py) | Auth, JWT, refresh rotation/reuse, RBAC, ownership |
| [`test_artha_connect_security.py`](../../tests/test_artha_connect_security.py) | Consent scope/revocation, CSV security, rollback, deduplication |
| [`test_artha_sentinel_validation.py`](../../tests/test_artha_sentinel_validation.py) | Causal baseline isolation, rule boundaries, paise precision |
| [`test_artha_trace_security.py`](../../tests/test_artha_trace_security.py) | Graph isolation, direction/cycle bounds, stale relationship safety |
| [`test_artha_alert_security.py`](../../tests/test_artha_alert_security.py) | Alert source integrity, correlation, lifecycle concurrency |
| [`test_artha_response_security.py`](../../tests/test_artha_response_security.py) | Evidence vault upload safety, SHA-256 integrity, custody |
| [`test_artha_intel_security_hardening.py`](../../tests/test_artha_intel_security_hardening.py) | HMAC/AEAD protection, evidence-backed verification, provenance |
| [`test_artha_external_providers.py`](../../tests/test_artha_external_providers.py) | Provider allowlisting, SSRF/DNS-rebinding, timeouts, conflict handling |
| [`test_evidence_encryption_and_ratelimit.py`](../../tests/test_evidence_encryption_and_ratelimit.py) | Envelope `AES-256-GCM` encryption & `DistributedRateLimiter` |
| [`test_enterprise_security.py`](../../tests/test_enterprise_security.py) | Cross-cutting enterprise security controls |
| [`test_security_assurance_m18.py`](../../tests/test_security_assurance_m18.py) | Milestone 18 auth rate-limit & security assurance regressions |
| [`test_postgresql_readiness.py`](../../tests/test_postgresql_readiness.py) | PostgreSQL 16 compatibility & concurrency readiness |
