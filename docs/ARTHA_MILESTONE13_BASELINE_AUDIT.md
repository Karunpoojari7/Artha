# ARTHA Milestone 13 — Baseline & Architecture Audit

**Date:** 2026-12-23  
**Branch:** `main` (`29450e1`)

## 1. Repository & Module Status
- **Backend (`backend/app/modules/`)**:
  - `artha_guard`: Argon2id auth, JWT + rotating refresh tokens, RBAC (`customer`, `analyst`, `admin`), ownership checks, `audit_events`, login rate limiting (`429`).
  - `artha_connect`: Connections, scoped consents (`ingest` vs `read`), CSV import with preview/deduplication, integer-paise `Transaction` records.
  - `artha_sentinel`: Per-transaction feature engineering, 10 deterministic rules, Isolation Forest anomaly scoring (`RiskAssessment`).
  - `artha_trace`: Entity resolution, NetworkX `MultiDiGraph`, bounded forward/backward path tracing.
  - `artha_alert`: Alert ingestion, 24h transaction correlation, lifecycle state machine, assignments, comments, in-app notifications.
  - `artha_response`: Investigation cases, AES-256-GCM (`ARTHAENC1`) evidence vault + SHA-256 verification, append-only custody, timeline, findings, 1930 report.
  - `artha_intel`: 12 pattern detectors, cross-module correlation, network intelligence, `intel-score-v1.0`, `/v1/intel/*` APIs.
- **Web (`apps/web`)**: Next.js 16.5.3 + React 19 Analyst Console with 0 prod npm vulnerabilities, CSP/security headers, and 15 Vitest tests.
- **Mobile (`apps/mobile`)**: Flutter 3.50.1 Android app with `FlutterSecureStorage`, 0 `flutter analyze` issues, and 6 tests.
- **Known Host Blockers**: PostgreSQL 16 (Docker Desktop `com.docker.service` stopped) and Android SDK (not installed on host).
