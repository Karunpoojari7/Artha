# ARTHA Platform — Development Log

## 2026-12-23 — Phase 0: Architecture & Engineering Initialization

- **Documentation Review:** Reviewed all 20 Markdown documents in `../ARTHA-Documentation`. Confirmed no separate SHA-256 manifest file was included in the provided archive.
- **Repository Initialization:** Created `ARTHA-Platform` with modular directories for `apps/mobile`, `apps/web`, `backend` (preserving all 7 core ARTHA module boundaries), `intelligence`, `threat_intelligence`, `security`, `infrastructure`, `tests`, and `docs`. Initialized Git repository on `main`.
- **Backend Foundation:** Implemented `app/core/config.py` (with production secret validation), `app/core/logging.py` (structured JSON + PII/secret redaction + `X-Correlation-ID`), `app/core/errors.py` (standard ARTHA error envelope), `app/core/security.py` (HTTP security headers), `app/core/database.py` (SQLAlchemy 2.0 engine + health check), and `app/main.py` (`/v1/health`, `/v1/health/ready`).
- **Database & Migrations:** Created ORM models in `app/models/base.py` and Alembic migration `0001_initial_schema` covering `users`, `financial_connections`, `bank_accounts`, `consents`, `consent_events`, `transactions` (minor units `BIGINT` + provider-scoped unique constraint), `risk_assessments` (bounded score `0..100`), `alerts`, `incidents`, `incident_evidence`, `threat_indicators`, and `audit_events`.
- **Docker Infrastructure:** Added non-root `backend/Dockerfile`, `docker-compose.yml` (PostgreSQL 16, Redis 7, RabbitMQ 3, FastAPI backend), and `infrastructure/postgres/init.sql` (`pgcrypto`).

## 2026-12-23 — Milestone 1: ARTHA GUARD (Identity, RBAC, Ownership & Audit)

- **Schema & Migration:** Added `password_hash`, `display_name`, `preferences` to `users` and created `refresh_tokens` table in `0002_artha_guard_auth.py`.
- **Auth & Cryptography:** Implemented Argon2id password hashing, short-lived JWT access tokens, opaque rotating refresh tokens stored as SHA-256 hashes, and automatic token-family revocation on refresh token replay.
- **API Endpoints:** Wired `/v1/auth/register`, `/v1/auth/login`, `/v1/auth/refresh`, `/v1/auth/logout`, and `/v1/users/me` (`GET`, `PATCH`, `DELETE`).
- **Authorization & Audit:** Implemented `require_roles` (RBAC), `enforce_ownership` (BOLA/IDOR protection), and `record_audit_event` persisting security events to `audit_events`.

## 2026-12-23 — Milestone 2: ARTHA CONNECT (Connections, Consents & Ingestion)

- **Schema & Migration (`0003_artha_connect.py`):** Extended `financial_connections` (source type, coverage, freshness), `consents` (`connection_id`), and `transactions` (counterparty, UPI ref, merchant, fingerprint, batch/raw links); added `import_batches` and `raw_transaction_records`.
- **Connections & Consents:** Implemented `/v1/connections/*` and `/v1/consents/*` with strict ownership checks, consent history, revocation, expiry enforcement, and audit events.
- **Ingestion, Normalization & Deduplication:** Implemented `/v1/transactions/*` with exact `Decimal`-to-paise `BIGINT` conversion, CSV preview/atomic import with formula-injection sanitization, provider-scoped deduplication, and synthetic Indian UPI/IMPS/NEFT/RTGS/ATM/POS generator.

## 2026-12-23 — Milestone 2 Security & Data Integrity Review

- **Consent & Scope Hardening:** Enforced `consent.provider_id == connection.provider_id` and `consent.scope["transactions"]` in `verify_active_consent`.
- **CSV & Concurrency Hardening:** Added explicit field-length bounds matching PostgreSQL `VARCHAR` limits, per-row savepoints (`db.begin_nested()`) for concurrent `IntegrityError` handling, and `SQLAlchemyError` rollback handling.
- **Verification:** Documented findings in `docs/MILESTONE_2_SECURITY_REVIEW.md` and added 7 security/concurrency/integrity tests in `tests/test_artha_connect_security.py`.

## 2026-12-23 — Milestone 3: ARTHA SENTINEL (Fraud Detection & Risk Intelligence)

- **Schema & Migration (`0004_artha_sentinel.py`):** Extended `risk_assessments` and added `detection_rules`, `detection_findings`, `assessment_evidence_refs`, and `ml_model_versions`.
- **Intelligence Layer (`intelligence/`):** Implemented leakage-free Decimal-safe feature engineering (`features.py`), 10 versioned deterministic rules across 5 categories (`rules.py`), and separated synthetic Isolation Forest training/inference with SHA-256 artifact verification (`anomaly.py`).
- **API & Security (`artha_sentinel/`):** Implemented `/v1/risk/assess`, `/v1/risk/assessments`, `/v1/risk/assessments/{id}`, `/v1/risk/assessments/{id}/findings`, `/v1/risk/rules`, `/v1/risk/engine`, and analyst/admin-only `/v1/risk/models/train-baseline` with ownership enforcement and audit logging.

## 2026-12-23 — Milestone 3 Security, Feature & ML Validation

- **Hardening:** Added configurable rule thresholds (`thresholds_override`), per-category correlation dampening (`_aggregate_rule_score`), `np.isfinite` ML input validation, trusted `_ARTIFACTS_DIR` path containment check, and explicit model rollback (`POST /v1/risk/models/{model_version}/activate`).
- **Verification:** Documented in `docs/MILESTONE_3_SECURITY_AND_MODEL_REVIEW.md` and tested in `tests/test_artha_sentinel_validation.py`.

## 2026-12-23 — Milestone 4: ARTHA TRACE (Relationship Graph & Money-Trail Engine)

- **Schema & Migration (`0005_artha_trace.py`):** Added `trace_graph_builds`, `trace_entities`, `trace_relationships`, and `trace_entity_evidence`.
- **Graph & Entity Resolution (`intelligence/trace_graph.py`):** Implemented identifier normalization without fuzzy merging, generic identifier confidence down-weighting, NetworkX `MultiDiGraph` construction, bounded forward/backward multi-hop tracing, shared counterparties, high-connectivity, pass-through leads, bounded cycles, and connected components.
- **API & SENTINEL Correlation (`artha_trace/`):** Implemented `/v1/trace/*` endpoints with strict user ownership, bounded traversal, read-only SENTINEL assessment correlation, and audit logging.

## 2026-12-23 — Milestone 4 Graph Integrity & Security Review

- **Hardening:** Purged stale `TraceEntity` / `TraceEntityEvidence` on rebuild after disconnection, added `SQLAlchemyError` rollback protection, enforced `Literal` enum validation on node/edge queries, and added date/amount range validation on `MoneyTraceRequest`.
- **Verification:** Documented in `docs/MILESTONE_4_SECURITY_REVIEW.md` and tested in `tests/test_artha_trace_security.py`.

## 2026-12-23 — Milestone 5: ARTHA ALERT (Alerting, Lifecycle, Collaboration & Notifications)

- **Schema & Migration (`0006_artha_alert.py`):** Extended `alerts` and added `alert_source_references`, `alert_lifecycle_events`, `alert_assignments`, `alert_comments`, `alert_escalations`, `notifications`, and `alert_policies`.
- **Engine & Service (`artha_alert/`):** Implemented SENTINEL/TRACE alert ingestion, transaction-level correlation, unique source-reference deduplication, `NEW -> ACKNOWLEDGED -> IN_REVIEW -> ESCALATED -> RESOLVED/DISMISSED` state machine, analyst assignment, internal/public comments, escalation, in-app notifications, and SQL dashboard metrics/trends.
- **Verification:** Documented in `docs/ARTHA_ALERT_*.md` and tested in `tests/test_artha_alert.py`.

## 2026-12-23 — Milestone 5 Security, Correlation & Lifecycle Review

- **Hardening:** Added atomic compare-and-swap status updates (`409 CONCURRENT_STATUS_CONFLICT`), 24h configurable correlation window (`POL-CORR-WINDOW`), `IntegrityError` recovery on TRACE alert ingestion, `409 ALREADY_ESCALATED` guard, and idempotent same-analyst assignment.
- **Verification:** Documented in `docs/ARTHA_ALERT_SECURITY_REVIEW.md` and tested in `tests/test_artha_alert_security.py`.

## 2026-12-23 — Milestone 6: ARTHA RESPONSE (Investigation & Case Management)

- **Schema & Migration (`0007_artha_response.py`):** Added `investigation_cases`, `case_alerts`, `case_assignments`, `case_evidence`, `evidence_custody_events`, `case_timeline_events`, `case_notes`, `case_tasks`, and `case_findings`.
- **Service & Evidence Vault (`artha_response/`):** Implemented case lifecycle with atomic CAS transitions, SHA-256 evidence vault with executable rejection & tamper detection, append-only chain of custody, timeline, workspace notes/tasks, evidence-backed findings, and investigation report with official India `1930` / `cybercrime.gov.in` guidance.
- **Verification:** Tested in `tests/test_artha_response.py`.

## 2026-12-23 — Milestone 6 Independent Security & Integrity Review

- **Hardening:** Added 64 KB streaming upload limit (`413`), atomic `tempfile`+`os.replace` writes with orphaned-file cleanup on DB rollback, PDF `%%EOF` & active-action rejection, symlink guards, filename header sanitization, service-layer RBAC, `internal` evidence download restriction, and custodian transfer validation.
- **Verification:** Documented in `docs/ARTHA_RESPONSE_SECURITY_REVIEW.md` and tested in `tests/test_artha_response_security.py`.

## 2026-12-23 — Milestone 7: Platform Integration & End-to-End Verification

- **Integration Audit:** Inspected all 6 modules, 39 database tables (`0001`–`0007`), and `main.py` router wiring; documented integration matrix in `docs/ARTHA_PLATFORM_INTEGRATION_AUDIT.md`.
- **Synthetic E2E Scenario & Tests:** Added deterministic `datasets/synthetic/artha_e2e_scenario.csv` and `tests/integration/test_artha_end_to_end.py` verifying the full `GUARD -> CONNECT -> SENTINEL -> TRACE -> ALERT -> RESPONSE` workflow, correlation ID propagation, and cross-module security boundaries.
- **PostgreSQL Status:** Explicitly marked pending because Docker Desktop daemon is not running on the local host.













## 2026-12-23 — Milestone 8: Web Analyst Console (`apps/web`)

- **Frontend Stack:** Initialized Next.js 15 / React 19 / TypeScript / Tailwind CSS v4 application in `apps/web` with enterprise light theme (`#0F172A` navy sidebar, `#1D4ED8` restrained blue accents, `#FFFFFF` cards, `#F8FAFC` canvas).
- **Auth & Security:** Implemented `AuthProvider` (`src/lib/auth-context.tsx`) holding JWTs strictly in React memory (zero `localStorage`/`sessionStorage`), protected routes via `AppShell`, role-gated controls, and JSX-escaped rendering.
- **Workspaces Connected to `/v1` APIs:** Implemented Executive Overview (`/`), Alert Management & Notifications (`/alerts`), Investigation Case Workspace & Evidence/Report (`/cases`), Transaction Explorer with integer-paise INR formatting (`/transactions`), Interactive SVG TRACE Relationship Explorer (`/trace`), SENTINEL Risk & Model Governance Workspace (`/sentinel`), and CONNECT Connections/Consents/CSV Preview & Import (`/connect`).
- **Verification & Docs:** Added 5 Vitest + Testing Library suites (`13 passed`), passed `next lint` and `next build`, and authored `docs/ARTHA_WEB_CONSOLE_ARCHITECTURE.md`, `docs/ARTHA_WEB_CONSOLE_USER_GUIDE.md`, and `docs/ARTHA_WEB_CONSOLE_SECURITY.md`.

## 2026-12-23 — Milestone 9: Database, Live Integration & Deployment Readiness

- **PostgreSQL & Docker Diagnosis:** Verified `com.docker.service` is `Stopped`/`Manual` and cannot be started without host elevation (`open //./pipe/dockerDesktopLinuxEngine` unavailable), and no local PostgreSQL server binary is installed. Documented exact blocker and verification runbook in `docs/ARTHA_POSTGRESQL_VERIFICATION.md`.
- **Auth Lifecycle Hardening:** Implemented single-flight in-memory refresh token rotation (`refreshPromiseRef` + `registerAuthHandlers`) in `apps/web/src/lib/api.ts` and `auth-context.tsx`, plus session-expired banner on `/login`.
- **Live Browser Integration (Playwright):** Added `apps/web/e2e/artha_live.spec.ts` and `scripts/run_live_e2e.ps1`; fixed two `cases/page.tsx` schema mismatches (`CaseCreateRequest` `description`/`priority_level` and evidence `category="document"`/`access_classification="internal"`). All 3 live E2E tests passed against running FastAPI + Next.js (isolated SQLite runtime DB).
- **Backup & Recovery + Readiness Docs:** Authored `scripts/backup_artha.ps1`, `scripts/restore_artha.ps1`, `docs/ARTHA_RUNTIME_READINESS_AUDIT.md`, `docs/ARTHA_LIVE_INTEGRATION_TESTING.md`, `docs/ARTHA_BACKUP_RECOVERY.md`, and `docs/ARTHA_DEPLOYMENT_READINESS.md`.

## 2026-12-23 — Milestone 10: ARTHA INTEL (Advanced Financial Crime Intelligence)

- **Schema & Migration (`0008_artha_intel.py`):** Added `intel_analyses`, `intel_findings`, `intel_correlations`, `intel_recommendations`, and `intel_review_events`.
- **Intelligence Engine (`artha_intel/`):** Implemented 12 deterministic pattern detectors (`INTEL-PAT-01`..`12`), cross-module correlation without exposure double-counting, TRACE network intelligence (`OBSERVED`/`INFERRED`/`HYPOTHESIS`), and transparent `intel-score-v1.0` lead prioritization.
- **API & Web Console:** Mounted `/v1/intel/*` in `main.py` and integrated `apps/web/src/app/intel/page.tsx` into the Analyst Console.
- **Verification:** Added `tests/test_artha_intel.py` and `apps/web/src/__tests__/intel.test.tsx`.

## 2026-12-23 — Milestone 11: Mobile Analyst Application (`apps/mobile`)

- **Flutter App (`apps/mobile`):** Scaffolded Android-targeted Flutter 3.50.1 / Dart 3.14.0 application with enterprise light theme, responsive `NavigationRail` (tablet) / `NavigationBar` (phone), `FlutterSecureStorageStore`, and single-flight `Completer` refresh-token rotation in `AuthController`.
- **Workspaces Connected to `/v1`:** Implemented Login, Overview Dashboard, Alerts (filter + confirmation dialogs + role-gated escalation), Cases (timeline + evidence integrity check without caching), Transactions/SENTINEL/INTEL segmented view, TRACE relationship explorer, and In-App Notifications.
- **Verification & Docs:** Added `test/auth_and_api_test.dart` and `test/widget_flows_test.dart`, authored `docs/ARTHA_MOBILE_*.md`, and documented Android SDK absence for APK compilation.

## 2026-12-23 — Milestone 12: Enterprise Security, Deployment & Pilot Readiness

- **Security & Observability Hardening:** Added `SlidingWindowRateLimiter` (`429`) on `/v1/auth/login`, `OpsMetricsRegistry` + role-gated `GET /v1/ops/metrics` (`analyst`/`admin`), Next.js `Content-Security-Policy` + security headers in `apps/web/next.config.ts`, and `android:usesCleartextTraffic="false"` in `apps/mobile`.
- **Security Regression Suite:** Added `tests/test_enterprise_security.py` verifying login rate limiting, security headers, privilege-escalation/RBAC on `/v1/ops/metrics`, and immediate disabled-account revocation across access and refresh tokens.
- **Enterprise Readiness Documentation:** Created `ARTHA_ENTERPRISE_THREAT_MODEL.md`, `ARTHA_ENTERPRISE_SECURITY_REVIEW.md`, `ARTHA_OBSERVABILITY.md`, `ARTHA_DEPLOYMENT_ARCHITECTURE.md`, `ARTHA_PILOT_READINESS_CHECKLIST.md`, `ARTHA_PRIVACY_AND_REGULATORY_REVIEW.md`, and `ARTHA_DEPENDENCY_INVENTORY.md`.

## 2026-12-23 — Milestone 12.1: Enterprise Readiness Blocker Remediation

- **npm Audit Remediation:** Upgraded `next` and `eslint-config-next` to `16.5.3` (`eslint.config.mjs` flat config), resolving both `postcss` vulnerabilities (`npm audit --omit=dev` now reports 0 vulnerabilities).
- **Evidence Encryption at Rest:** Implemented `AES-256-GCM` envelope encryption (`ARTHAENC1`) and DEK/KEK rotation (`evidence_crypto.py`) in `evidence_store.py`, preserving SHA-256 plaintext verification and custody history.
- **Multi-Tenancy & Distributed Rate Limiting Designs:** Authored `ARTHA_MULTI_TENANCY_ARCHITECTURE.md` (ADR-012 + PostgreSQL RLS) and `ARTHA_RATE_LIMITING_ARCHITECTURE.md` (Redis Lua sliding-window design).
- **Environment Blockers:** Re-verified PostgreSQL 16 (Docker Desktop `com.docker.service` stopped/requires elevation) and Android APK build (`flutter doctor` reports missing Android SDK) remain blocked on host.

## 2026-12-23 — Milestone 13: Institutional Pilot Simulation & Financial Crime Validation

- **Synthetic Pilot Datasets (`datasets/pilot/`):** Created 5 deterministic Indian financial-crime scenarios (45 total transactions across Mule Activity, Layered Money Trail, Account Takeover, Merchant Anomalies, and Benign Activity) with ground-truth labels.
- **SENTINEL & TRACE Validation (`tests/test_pilot_simulation.py`):** Evaluated SENTINEL against all 45 synthetic transactions (`TP=16, FP=0, TN=22, FN=7, Precision=1.00, Recall=0.70, F1=0.82`) with 0 false positives on benign activity, verified TRACE forward/backward paths and source provenance, and validated negative/security paths.
- **Readiness Classification:** Internal Synthetic Demonstration **APPROVED**; Controlled Institutional Pilot **CONDITIONAL** (pending PostgreSQL 16 + Android SDK verification); Production **NOT APPROVED**.

## 2026-12-23 — Milestone 13.1: Detection Evaluation Hardening & Infrastructure Verification

- **Expanded Synthetic Datasets (`datasets/pilot_expanded/`):** Generated 550 deterministic synthetic transactions (`275` tuning + `275` holdout, `seed=20261223`) across Scenarios A–E with isolated `ground_truth.json` labels.
- **Threshold Sensitivity & FN Analysis (`tests/test_sentinel_hardening_eval.py`):** Evaluated thresholds `25/30/35/45/55` on tuning and verified `threshold=35` on independent holdout (`TP=118, FP=0, TN=155, FN=2, P=1.000, R=0.983, F1=0.992`). Documented the 2 onset FNs (`HA_S_000`, `HB_S_000`) caused by causal non-leaking sliding windows.
- **Deployment Classification & Host Blockers:** Classified requirements across Models A–D (`ARTHA_DEPLOYMENT_MODEL_REQUIREMENTS.md`); re-confirmed PostgreSQL 16 (Docker elevation) and Android SDK (not installed) remain blocked on host.

## Milestone 13.2 — Temporal Detection, Generalisation & Investigation Intelligence
- **Three-Stage Temporal Detection (`intelligence/features.py`, `artha_sentinel`):** Implemented `compute_temporal_stage_features` and non-destructive `Stage A (immediate)`, `Stage B (evolving)` (`POST /v1/risk/assess/evolving`), and `Stage C (retrospective)` (`POST /v1/risk/assess/retrospective`) preserving original `RiskAssessment` rows and timestamps.
- **Event-Time Sequencing:** Fixed non-UTC timezone normalization (`dt.astimezone(UTC)`) before IST conversion and enforced deterministic `(occurred_at_utc, str(id))` sorting.
- **Independent Temporal Challenge & 10-Rule Ablation:** Generated `datasets/temporal_challenge/` (70 txs, 5 accounts; Immediate `F1=0.8182`, Retrospective `F1=0.9600`, `0` FP) and executed leave-one-out ablation across all 10 SENTINEL rules (`ARTHA_TEMPORAL_DETECTION_EVALUATION.md`, `ARTHA_RULE_ABLATION_ANALYSIS.md`).
- **ALERT, TRACE & Explanations:** Validated ALERT 24h correlation/dedup/dismissal preservation, TRACE forward/backward trails, and structured `explanation_details` (`ARTHA_ALERT_CORRELATION_VALIDATION.md`, `ARTHA_INVESTIGATION_EXPLANATION_MODEL.md`).

## Milestone 13.3 — Temporal Validation Completion & Adversarial Financial Behaviour Testing
- **Three-Stage Temporal Evaluation (`scripts/run_three_stage_temporal_eval.py`):** Evaluated `datasets/temporal_challenge/` across `immediate` (`TP=9, FP=0, FN=4, F1=0.8182`), `evolving_15m` (`TP=12, FP=0, FN=1, F1=0.9600`, avg tx evidence delay `4.25 min`), `evolving_60m` (`F1=0.9600`, `7.50 min`), and `retrospective` (`TP=12, FP=0, FN=1, F1=0.9600`).
- **Event-Time Adversarial & ALERT Integration (`tests/test_temporal_adversarial_and_three_stage.py`):** Verified all 10 adversarial event-time scenarios (chronological, out-of-order, delayed arrival, identical timestamps, duplicates, repeated `provider_transaction_id`, missing timestamps `422 CSV_VALIDATION_FAILED`, UTC/IST midnight boundary, `-900s/-901s` sliding windows, non-destructive retrospective re-evaluation) plus ALERT correlation, escalation, and 3-assessment audit completeness.
- **Account-Disjoint Generalisation (`datasets/temporal_generalisation/`):** Built 165-tx dataset across 12 disjoint accounts (`tuning`, `validation`, `holdout`), achieving Holdout Evolving/Retrospective `F1=1.0000` (`0` FP).
- **Three-Stage Rule Ablation:** Measured leave-one-out F1 deltas across all 10 rules for Immediate, Evolving (`15m`), and Retrospective (`CP-002`: `-0.3476 / -0.2600 / -0.2600`; `VEL-001`: `-0.1182 / -0.1981 / -0.1418`; `VAL-002`: `-0.2626 / -0.1418 / -0.1418`).

## Milestone 14 — ARTHA INTEL: Financial Crime Intelligence & Investigation Context
- **Data Model & Migration (`0009_artha_intel_context.py`):** Added `IntelIndicator`, `IntelContextRelationship`, and `IntelIndicatorEvent` with masked `protected_value`, duplicate fingerprint constraint, epistemic classification, and provenance fields.
- **Provider & SSRF Safety (`provider.py`):** Added `IntelProviderAdapter` + `SyntheticInfrastructureIntelProvider` with strict SSRF/private-IP/URL validation (`422` on unsafe inputs, `503` on simulated provider failure).
- **Integrations & Lifecycle (`context_service.py`, `router.py`):** Added `NEW -> UNDER_REVIEW -> VERIFIED / REJECTED / EXPIRED` lifecycle with RBAC/audit, non-mutating SENTINEL context, contextual TRACE relationships, ALERT context enrichment/acknowledgement, and RESPONSE case linkage.
- **Web & Mobile UI:** Extended `apps/web/src/app/intel/page.tsx` with indicator search, creation, infra lookup, verification actions, and TRACE context; updated `apps/mobile/lib/screens/transactions_intel_screen.dart` with read-only indicator summaries.

## Milestone 14.1 — Intelligence Security Hardening & Evidence-Based Verification
- **Sensitive Identifier Protection (`crypto.py`):** Upgraded `IntelIndicator` fingerprinting to keyed HMAC-SHA256 with multi-key rotation and legacy SHA-256 read compatibility; added AES-256-GCM (`AEAD1:...`) at-rest encryption for `bank_account`, `phone`, and `device` values.
- **Evidence-Backed Verification & Concurrency (`context_service.py`):** Required documented `reason` (`>= 5` chars) and supporting evidence/basis before `VERIFIED`, preserved `origin_immutable`, and enforced atomic conditional updates (`409 CONCURRENT_LIFECYCLE_CONFLICT`).
- **Relationship Integrity & Web UI:** Blocked relationships on `EXPIRED`/`REJECTED` indicators, flagged contradictory relationships, and enhanced `apps/web/src/app/intel/page.tsx` with provenance, verification basis/reason inputs, and review history.

## Milestone 15 — External Intelligence Integration & Trusted Provider Framework
- **Provider Framework & Transport (`provider.py`):** Added `ProviderConfig`, `ProviderHealthState`, `validate_outbound_endpoint()` (HTTPS + allowlist + DNS private/reserved IP blocking), `ProtectedProviderTransport` (redirect blocking, timeouts, max response bytes, rate/retry limits, protected credentials), and 3 synthetic adapters (`synthetic_infra_v1`, `synthetic_threat_feed_v1`, `synthetic_fraud_intel_v1`).
- **Correlation & Conflict Management (`provider_service.py`, `router.py`):** Added `GET /v1/intel/providers` and `POST /v1/intel/providers/query` with stale filtering, conflict detection (`contested`), and reliability-aware corroboration without score averaging.
- **Web UI (`apps/web/src/app/intel/page.tsx`):** Added allowlisted provider status badges and `Compare Sources` multi-provider comparison display; kept Mobile read-only.

## Milestone 16 — PostgreSQL 16, Infrastructure Validation & Deployment Foundation
- **Docker & PostgreSQL Config:** Fixed `backend/Dockerfile` + `docker-compose.yml` build context so `intelligence/` is included in container builds; added least-privilege `artha_app` role in `infrastructure/postgres/init.sql` and `.env.example`; validated `docker-compose config -q` (`exit 0`).
- **Shared Rate Limiting (`rate_limit.py`):** Implemented `DistributedRateLimiter` using Redis sorted sets (`artha:ratelimit:<key>`) with automatic fallback to `SlidingWindowRateLimiter`.
- **Verification & Host Blocker:** Verified `0001`–`0009` schema, `BIGINT` paise, rollback isolation, and health sanitization on SQLite (`tests/test_infrastructure_and_deployment.py`). Live PostgreSQL 16 execution and `pg_dump`/`pg_restore` remain blocked on host (`com.docker.service` stopped; no local PostgreSQL 16 installed).

## Milestone 16.1 — Infrastructure Blocker Resolution & Real Environment Verification
- **Preflight & Exact Blockers:** Confirmed `docker ps` fails (`open //./pipe/dockerDesktopLinuxEngine: The system cannot find the file specified`, `com.docker.service` `Stopped`/`Manual`) and `flutter doctor -v` reports `Unable to locate Android SDK` (`Java 21.0.10` and `Flutter 3.50.1` present, `ANDROID_HOME` unset).
- **Regressions Executed:** Backend Ruff (`All checks passed!`), SQLite pytest (`79 passed, 2 skipped`), Web (`vitest` 15 passed, ESLint 0 errors, Next.js `11/11` pages), Mobile (`flutter analyze` 0 issues, `flutter test` 6/6 passed).
- **Honest Status:** PostgreSQL 16 migrations/concurrency/backup-restore and Android debug APK build remain **BLOCKED** pending elevated Docker Desktop startup and Android SDK installation.

## Milestone 17 — Enterprise Web Analyst Console: Investigation Workflow & E2E Validation
- **Web Workspace Enhancements (`apps/web/src/app/`):** Added `NEW` INTEL indicator summary on Dashboard (`/`), inferred INTEL transaction context panel on `/transactions`, and cluster/cycle signals + separate contextual intelligence edges on `/trace`.
- **Playwright Live E2E (`apps/web/e2e/artha_live.spec.ts`):** Extended full analyst workflow to include `/alerts` and `/intel` multi-source `Compare Sources` conflict detection (`CONFLICT DETECTED`) alongside CONNECT, Transactions, SENTINEL, TRACE, Cases, and session lifecycle.

## Milestone 18 — Enterprise Security Assurance, Privacy & Compliance Readiness
- **Remediation (`M18-01`):** Added `auth_rate_limiter.check(...)` to `/v1/auth/register` and `/v1/auth/refresh` in `artha_guard/router.py` keyed on `request.client.host` (resistant to `X-Forwarded-For` spoofing).
- **Security Assurance Tests (`tests/test_security_assurance_m18.py`):** Verified JWT `alg=none` rejection, disabled-account denial, mass-assignment prevention, security headers, SQLi parameterization, IDOR denial, and refresh rate-limit enforcement.
- **Compliance & Supply Chain:** Verified `npm audit --omit=dev` (`0` vulnerabilities) and documented DPDP Act 2023, RBI, and CERT-In 2022 technical readiness vs. legal/operational gaps.

## Milestone 19 — Institutional Pilot Readiness & Controlled Financial Crime Validation
- **10-Scenario Pilot Suite (`datasets/pilot_m19/`):** Generated 108 synthetic transactions across 10 scenarios (`M19-S01`..`M19-S10`) and evaluated 3-stage detection + threshold sensitivity (`Immediate F1=0.9333`, `Evolving 15m F1=0.9412`, `Account Recall=1.0000`, `Account Precision=1.0000`).
- **7-Module Investigation Validation (`tests/test_milestone19_pilot_validation.py`):** Verified `GUARD -> CONNECT -> SENTINEL -> TRACE -> ALERT -> RESPONSE -> INTEL` end-to-end including AES-256-GCM evidence upload/download, SHA-256 integrity, report generation, and evidence-backed INTEL verification.
