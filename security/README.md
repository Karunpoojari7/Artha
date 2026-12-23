# ARTHA Security Engineering Centre

> [!IMPORTANT]
> **Assurance Boundary & Disclaimer**
> This directory is a **security engineering, documentation, and assurance foundation**, **not** proof that ARTHA is production-certified or legally compliant. Every control documented here is mapped to its actual source-code location and automated test coverage, and open host/operational gaps (live PostgreSQL 16 execution, Android APK compilation, external KMS/SIEM) are explicitly tracked.

## Purpose & Audiences

| Audience | Primary Entry Points | Purpose |
| --- | --- | --- |
| **Developers** | [`developers/SECURE_CODING_STANDARDS.md`](./developers/SECURE_CODING_STANDARDS.md), [`developers/SECURITY_POLICIES.md`](./developers/SECURITY_POLICIES.md) | Build and maintain ARTHA securely across FastAPI, Next.js, and Flutter. |
| **Security Engineers** | [`engineering/THREAT_MODEL.md`](./engineering/THREAT_MODEL.md), [`engineering/CONTROL_CATALOG.md`](./engineering/CONTROL_CATALOG.md), [`engineering/INCIDENT_RESPONSE_PLAYBOOKS.md`](./engineering/INCIDENT_RESPONSE_PLAYBOOKS.md) | Analyze STRIDE threats, verify controls in source code, manage keys/vulnerabilities, and execute IR playbooks. |
| **Threat Intel Engineers** | [`threat_intelligence/INTEL_SECURITY_AND_POISONING_GUIDE.md`](./threat_intelligence/INTEL_SECURITY_AND_POISONING_GUIDE.md) | Govern external provider SSRF safety, indicator cryptography, provenance, and intelligence-poisoning defenses. |
| **Institutional Reviewers** | [`assurance/SECURITY_ARCHITECTURE_OVERVIEW.md`](./assurance/SECURITY_ARCHITECTURE_OVERVIEW.md), [`assurance/SECURITY_MATURITY.md`](./assurance/SECURITY_MATURITY.md), [`assurance/SECURITY_GAP_REGISTER.md`](./assurance/SECURITY_GAP_REGISTER.md) | Inspect defense-in-depth architecture, maturity (0–5), evidence/tests, regulatory readiness, and open gaps. |

## Directory Structure

```text
security/
├── README.md
├── developers/
│   ├── SECURE_CODING_STANDARDS.md
│   ├── AUTH_RBAC_AND_SECRETS_GUIDE.md
│   ├── SECURITY_POLICIES.md
│   └── SECURITY_TESTING_CHECKLIST.md
├── engineering/
│   ├── THREAT_MODEL.md
│   ├── CONTROL_CATALOG.md
│   ├── CRYPTOGRAPHY_AND_KEY_MANAGEMENT.md
│   ├── VULNERABILITY_AND_REMEDIATION_REGISTER.md
│   └── INCIDENT_RESPONSE_PLAYBOOKS.md
├── assurance/
│   ├── SECURITY_ARCHITECTURE_OVERVIEW.md
│   ├── EVIDENCE_AND_AUDIT_INDEX.md
│   ├── REGULATORY_AND_PRIVACY_READINESS.md
│   ├── SECURITY_MATURITY.md
│   └── SECURITY_GAP_REGISTER.md
├── threat_intelligence/
│   └── INTEL_SECURITY_AND_POISONING_GUIDE.md
└── tests/
    ├── conftest.py
    └── test_security_engineering_suite.py
```
