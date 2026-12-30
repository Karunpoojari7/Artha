# ARTHA Zero-Downtime Shadow Kit — Architecture

## 1. Overview
The Shadow Kit is an isolated, read-only behavioural evaluation sidecar for **ARTHA Model 2 (`statistical_behavioral_v1`, `m2-1.0.0`)**. It runs completely independently from the main ARTHA web console, Flutter app, and PostgreSQL/Redis stack.

## 2. Data Flow
1. **Ingestion (`app/ingestion/`):** Reads CSV or JSONL exports using explicit bank-defined column mappings (`config/*.example.json`), validates types/bounds, and deduplicates `(account_ref, tx_ref)`.
2. **Privacy & Approval Gate (`app/privacy/`):** Enforces an active, unexpired `ApprovalRecord` (`CONSENT_REQUIRED_OR_REVOKED`) and applies tenant-scoped keyed HMAC-SHA-256 pseudonymisation (`SHADOW_HASH_SECRET`) before records reach Model 2.
3. **Model 2 Adapter & Causal Replay (`app/engine/`):** Invokes the exact production `compute_baseline_snapshot`, `is_causal_prior_transaction`, `extract_anomaly_features`, `detect_transaction_anomalies`, and `build_anomaly_summary` functions in strict causal order per customer/account.
4. **Direction Diagnostics & Evaluation (`app/engine/direction_diagnostics.py`, `app/evaluation/`):** Computes debit/credit medians and coverage/alert/latency metrics without altering `m2-1.0.0` scoring.
5. **Evidence & Integrity (`app/evidence/`):** Generates `executive_summary.json`, `evidence_bundle.jsonl`, `bank_pilot_brief.md`, and `manifest.json` (SHA-256 checksums).
6. **Administrative API (`app/api/`):** Localhost-bound FastAPI service (`/health`, `/ready`, `/api/v1/datasets/validate`, `/api/v1/evaluations/*`).
