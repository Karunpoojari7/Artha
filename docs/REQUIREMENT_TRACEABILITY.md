# ARTHA Platform — Requirement Traceability Matrix

Maps master requirements in `../ARTHA-Documentation` to `ARTHA-Platform` implementation artifacts.

| Requirement ID / Source | Requirement Summary | Implemented Artifact | Status |
|---|---|---|---|
| `SRS FR-001`, `FR-002` | Customer auth & per-resource ownership | `backend/app/modules/artha_guard/` (`router.py`, `service.py`, `dependencies.py`) | Implemented & Tested |
| `SRS FR-014` | Security-relevant audit events | `backend/app/modules/artha_guard/audit.py` (`audit_events`) | Implemented & Tested |
| `SRS FR-003`, `FR-004`, `FR-005` | Source freshness, synthetic data, CSV import | `backend/app/modules/artha_connect/` | Implemented & Tested |
| `SRS FR-006`, `FR-007`, `FR-008` | Canonical schema, provider-scoped deduplication, dual timestamps | `backend/app/models/base.py`, `backend/app/modules/artha_connect/normalizer.py` | Implemented & Tested |
| `SRS FR-009`, `FR-010`, `FR-011` | Versioned rules, score/reason storage, advisory-only | `intelligence/`, `backend/app/modules/artha_sentinel/`, `MILESTONE_3_SECURITY_AND_MODEL_REVIEW.md` | Implemented & Validated |
| `SRS FR-012` | Incident management | `backend/app/models/base.py` (`Incident`) | Schema Implemented |
| `SRS FR-013` | Consents, expiry, scope & revocation | `backend/app/modules/artha_connect/service.py` | Implemented & Tested |
| `PRD §6` ARTHA TRACE | Entity resolution, money-trail & network analysis | `intelligence/trace_graph.py`, `backend/app/modules/artha_trace/` | Implemented & Tested |
| `PRD §6` ARTHA ALERT | Alert correlation, lifecycle, escalation & notifications | `backend/app/modules/artha_alert/` | Implemented & Tested |
| `SRS FR-012`, `PRD §6` ARTHA RESPONSE | Case management, evidence SHA-256, custody, findings & 1930 report | `backend/app/modules/artha_response/`, `ARTHA_RESPONSE_SECURITY_REVIEW.md` | Implemented & Reviewed |
| `PRD §7`, `TEST_STRATEGY §3` | End-to-end workflow & cross-module isolation | `tests/integration/test_artha_end_to_end.py`, `datasets/synthetic/artha_e2e_scenario.csv` | Tested (SQLite; PG Pending) |
| `SRS §3` Security | No credentials/OTPs/PINs/CVVs/full account numbers in logs | `backend/app/core/logging.py` (`redact_sensitive_text`) | Implemented & Tested |
| `SRS §4` Data Integrity | Store monetary values as `BIGINT` minor units (paise) | `backend/app/models/base.py` (`Transaction.amount_minor`) | Implemented & Tested |
| `SRS §5` Error Handling | Stable error codes, safe messages, correlation IDs | `backend/app/core/errors.py`, `backend/app/main.py` | Implemented & Tested |
| `API_SPECIFICATION.md §1` | Versioned `/v1` REST API, CORS, security headers | `backend/app/main.py`, `backend/app/core/security.py` | Implemented & Tested |
| `SECURITY_REQUIREMENTS.md §6` | Non-root container, reproducible Docker environment | `backend/Dockerfile`, `docker-compose.yml` | Implemented |
| `PRODUCT_REQUIREMENTS.md §8` | Web Analyst Console (Overview, Alerts, Cases, Transactions, TRACE, SENTINEL, CONNECT) | `apps/web/src/app/*`, `apps/web/src/components/*` | Tested (Vitest + Build) |
| `TEST_STRATEGY.md §6` | Live Frontend-to-Backend Playwright E2E & Backup/Recovery Scripts | `apps/web/e2e/artha_live.spec.ts`, `scripts/backup_artha.ps1`, `scripts/restore_artha.ps1` | Tested (Live SQLite Runtime; PostgreSQL Pending Docker) |
| `AI_FRAUD_ENGINE.md §7` | ARTHA INTEL 12-pattern analytics, correlation, and `/intel` workspace | `backend/app/modules/artha_intel/*`, `apps/web/src/app/intel/page.tsx` | Tested (SQLite + Vitest; PostgreSQL Pending Docker) |
| `PRODUCT_REQUIREMENTS.md §9` | Android Mobile Analyst Application (`apps/mobile`) | `apps/mobile/lib/*`, `apps/mobile/test/*` | Tested (`flutter analyze` + `flutter test`; APK Build Pending Android SDK) |
| `SECURITY_REQUIREMENTS.md §1–9` | Enterprise Threat Model, Auth Rate Limit, Ops Metrics, Web CSP, Android Manifest Hardening | `backend/app/core/rate_limit.py`, `observability.py`, `apps/web/next.config.ts`, `tests/test_enterprise_security.py` | Tested (SQLite/Web/Flutter; PG & Android APK Pending) |
| `SECURITY_REQUIREMENTS.md §5` | Evidence Vault AES-256-GCM Envelope Encryption & Key Rotation | `backend/app/modules/artha_response/evidence_crypto.py`, `evidence_store.py` | Tested (Unit + Security Regression) |
| `TEST_STRATEGY.md §7` | Institutional Pilot Simulation (Scenarios A–E, SENTINEL Eval, TRACE & Security) | `datasets/pilot/*`, `tests/test_pilot_simulation.py` | Tested (SQLite + Live Playwright; PG & Android APK Pending) |
| `AI_FRAUD_ENGINE.md §8` | Expanded 550-tx SENTINEL threshold sensitivity & FN investigation | `scripts/generate_expanded_pilot_datasets.py`, `tests/test_sentinel_hardening_eval.py` | Tested (SQLite; 0 FP, F1=0.992 on Holdout) |
| `AI_FRAUD_ENGINE.md §8` | Three-stage temporal detection (immediate, evolving, retrospective) & 10-rule ablation | `intelligence/features.py`, `backend/app/modules/artha_sentinel/`, `datasets/temporal_challenge/`, `tests/test_temporal_detection_and_ablation.py` | Tested (SQLite; Immediate F1=0.8182, Retrospective F1=0.9600) |
| `AI_FRAUD_ENGINE.md §8` | Three-stage temporal evaluation, 10 adversarial event-time scenarios, account-disjoint generalisation & 3-stage rule ablation | `scripts/run_three_stage_temporal_eval.py`, `scripts/generate_account_generalisation_datasets.py`, `datasets/temporal_generalisation/`, `tests/test_temporal_adversarial_and_three_stage.py` | Tested (SQLite; Evolving 15m F1=0.9600, Holdout F1=1.0000) |
| `PRODUCT_REQUIREMENTS.md §7` | ARTHA INTEL indicators, provenance, SSRF-safe infra lookup, lifecycle & cross-module context | `backend/app/modules/artha_intel/`, `backend/alembic/versions/0009_artha_intel_context.py`, `tests/test_artha_intel_context.py`, `apps/web/src/app/intel/page.tsx` | Tested (SQLite; 73 backend tests passed, 2 PG-gated skipped) |
| `SECURITY_ARCHITECTURE.md §5` | Keyed HMAC fingerprints, AES-256-GCM sensitive indicator encryption, evidence-backed verification & concurrency-safe lifecycle | `backend/app/modules/artha_intel/crypto.py`, `backend/app/modules/artha_intel/context_service.py`, `tests/test_artha_intel_security_hardening.py` | Tested (SQLite; 75 backend tests passed, 2 PG-gated skipped) |
| `INTEGRATION_ARCHITECTURE.md §4` | Allowlisted external intelligence providers, SSRF/DNS-rebinding transport, multi-source correlation & conflict handling | `backend/app/modules/artha_intel/provider.py`, `provider_service.py`, `tests/test_artha_external_providers.py` | Tested (SQLite; 77 backend tests passed, 2 PG-gated skipped) |
| `DATABASE_DESIGN.md` / `SYSTEM_ARCHITECTURE.md` | PostgreSQL 16 deployment foundation, least-privilege DB role, Redis rate limiter & backup/restore coordination | `docker-compose.yml`, `backend/Dockerfile`, `infrastructure/postgres/init.sql`, `backend/app/core/rate_limit.py`, `tests/test_infrastructure_and_deployment.py` | Verified on SQLite (79 backend tests passed, 2 PG-gated skipped) |
| `TESTING_STRATEGY.md` | Milestone 16.1 preflight & regression verification (SQLite, Web, Mobile; PG16 & Android SDK blockers documented) | `docs/ARTHA_POSTGRESQL16_EXECUTION_REPORT.md`, `docs/ARTHA_ANDROID_BUILD_VERIFICATION.md`, `docs/ARTHA_MILESTONE16_1_REVIEW.md` | Verified (SQLite/Web/Mobile Pass; PG16/APK Blocked on Host) |
| `PRODUCT_REQUIREMENTS.md` / `API_SPECIFICATION.md` | Enterprise Web Analyst Console investigation workflows & live Playwright E2E | `apps/web/src/app/`, `apps/web/e2e/artha_live.spec.ts` | Verified (Vitest 15/15, Next build 11/11, Playwright E2E) |
