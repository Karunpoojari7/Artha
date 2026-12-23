# ARTHA Security Documentation & Assurance Foundation

> [!IMPORTANT]
> **Assurance Boundary & Disclaimer**
> This directory is a **documentation and assurance foundation**, **not** proof that ARTHA is secure, production-certified, or legally compliant. Every control, threat mitigation, and audit reference documented here must be **independently verified against the actual source code and runtime environment** before any institutional pilot or production deployment.

## Purpose & Audiences

This `security/` workspace organizes ARTHA's security knowledge into three audience-focused tracks:

| Audience | Directory | What You Will Find |
| --- | --- | --- |
| **Developers** | [`developers/`](./developers/SECURE_CODING_STANDARDS.md) | How to build and maintain ARTHA securely: coding standards, auth/RBAC/secrets usage, and pre-merge security testing checklists. |
| **Security Engineers** | [`engineering/`](./engineering/THREAT_MODEL.md) | Trust boundaries, threat model, module-by-module control catalog (with source-verification status), cryptography/KMS details, and the vulnerability & remediation register. |
| **Institutional Reviewers** | [`assurance/`](./assurance/SECURITY_ARCHITECTURE_OVERVIEW.md) | High-level security architecture, curated index of supporting audit reports & test suites, regulatory/privacy readiness mapping (DPDP/RBI/CERT-In), and explicit open gaps. |

## Directory Map

```text
security/
├── README.md
├── developers/
│   ├── SECURE_CODING_STANDARDS.md
│   ├── AUTH_RBAC_AND_SECRETS_GUIDE.md
│   └── SECURITY_TESTING_CHECKLIST.md
├── engineering/
│   ├── THREAT_MODEL.md
│   ├── CONTROL_CATALOG.md
│   ├── CRYPTOGRAPHY_AND_KEY_MANAGEMENT.md
│   └── VULNERABILITY_AND_REMEDIATION_REGISTER.md
└── assurance/
    ├── SECURITY_ARCHITECTURE_OVERVIEW.md
    ├── EVIDENCE_AND_AUDIT_INDEX.md
    └── REGULATORY_AND_PRIVACY_READINESS.md
```

## Platform Scope Covered

- **Backend (`backend/app/modules/`):** `artha_guard`, `artha_connect`, `artha_sentinel`, `artha_trace`, `artha_alert`, `artha_response`, `artha_intel`
- **Web Analyst Console (`apps/web/`):** Next.js / React frontend
- **Mobile Analyst App (`apps/mobile/`):** Flutter / Dart Android application
- **Infrastructure (`infrastructure/`, `docker-compose.yml`):** PostgreSQL 16, Redis 7, RabbitMQ 3, non-root FastAPI container

## Current Verification Posture (Summary)

- **Documented & Tested on SQLite / Local Dev:** Backend unit, integration, and security regression suites; Web Vitest, ESLint, Next.js build, and Playwright E2E; Flutter `analyze` and unit tests.
- **Pending / Blocked on Host Environment:** Live PostgreSQL 16 runtime/migration/concurrency execution (Docker Desktop daemon stopped on host) and Android APK compilation (Android SDK not installed on host).
- **Next Step:** Source-code-level verification of each control listed in [`engineering/CONTROL_CATALOG.md`](./engineering/CONTROL_CATALOG.md) against the implementation files.
