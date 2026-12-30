# ARTHA Zero-Downtime Shadow Kit — Implementation Audit

## 1. Existing Architecture
- **Backend (`backend/app/main.py`):** FastAPI modular monolith mounting `/v1` routers (`artha_guard`, `artha_connect`, `artha_sentinel`, `artha_trace`, `artha_alert`, `artha_response`, `artha_intel`, `artha_scam_detection`, `artha_anomaly_detection`).
- **Model 2 (`backend/app/modules/artha_anomaly_detection/`):**
  - `baseline_service.py`: `compute_baseline_snapshot`, `is_causal_prior_transaction`, `BASELINE_VERSION = "m2-base-1.0"`, `DEFAULT_WINDOW_DAYS = 90`, states `INSUFFICIENT_DATA`, `BUILDING`, `READY`, `STALE`.
  - `feature_extractor.py`: `extract_anomaly_features` reusing `intelligence/features.py` (`TxnRecord`, `FeatureVector`, `compute_transaction_features`).
  - `detector.py`: `detect_transaction_anomalies` (`statistical_behavioral_v1`, `m2-1.0.0`) across 6 categories (`amount`, `frequency`, `beneficiary`, `timing`, `behavioral`, `relationship`), outputs `NORMAL`, `ANOMALOUS`, `HIGHLY_ANOMALOUS`, `INSUFFICIENT_DATA`, `ANALYSIS_UNAVAILABLE`.
  - `explainer.py`: `build_anomaly_summary` (non-fraud framing).
  - `service.py` & `router.py`: DB-backed `/v1/anomalies/*` endpoints with `enforce_ownership`, `verify_active_consent`, `DistributedRateLimiter`, and `record_audit_event`.

## 2. Model 2 Reuse Strategy
- `shadow-kit/app/engine/model2_adapter.py` imports and invokes the **exact** production `compute_baseline_snapshot`, `is_causal_prior_transaction`, `extract_anomaly_features`, `detect_transaction_anomalies`, and `build_anomaly_summary` functions.
- Zero detector logic is copied or reimplemented. Parity tests in `shadow-kit/tests/test_model2_adapter.py` assert identical outputs between direct production calls and the Shadow Kit adapter.

## 3. Existing Transaction Contract
- Production Model 2 operates on `intelligence.features.TxnRecord(id: UUID, amount_minor: int, direction: "debit"|"credit", transaction_type: str|None, counterparty: str|None, occurred_at: datetime)`.
- Shadow Kit normalises bank CSV/JSONL rows (major/minor Decimal amounts -> `int` paise, ISO-8601 -> UTC `datetime`, `DR`/`CR` -> `DEBIT`/`CREDIT`, salted HMAC-SHA-256 pseudonyms -> `TxnRecord`).

## 4. Consent & Ownership Integration
- Main ARTHA CONNECT enforces `verify_active_consent` on `Consent` records; Shadow Kit operates out-of-band without DB access and therefore enforces a fail-closed `ApprovalRecord` gate (`CONSENT_REQUIRED_OR_REVOKED`) requiring `organization_id`, `evaluation_id`, `purpose`, `approved_scope`, `approval_ref`, `status == "active"`, `effective_at`, `expires_at`, `retention_deadline`, and `authorized_operator`.

## 5. Dependencies & Deployment Constraints
- `backend/pyproject.toml` pins Python `>=3.11`, FastAPI, Pydantic, SQLAlchemy, NumPy.
- Standalone `shadow-kit/Dockerfile` runs as non-root `shadow` (`uid 10001`), binds API to `127.0.0.1:8090` by default, mounts `/app/local_data:ro` and `/app/output:rw`, and drops network/privileges for offline execution.

## 6. Security Risks & Mitigations
- **Raw PII exposure:** Mitigated by keyed HMAC-SHA-256 pseudonymisation (`SHADOW_HASH_SECRET` required, fail-closed) + log/error redaction.
- **Unauthorised evaluation:** Mitigated by `ApprovalRecord` gate (`CONSENT_REQUIRED_OR_REVOKED`) and administrative API token + role checks (`401`/`403`).
- **Path traversal:** Mitigated by strict filename sanitization + `Path.resolve().is_relative_to(...)` containment within `/app/local_data` and `/app/output`.
- **Evidence tampering:** Mitigated by SHA-256 manifest generation (`manifest.json`) and `verify_evidence.py`.

## 7. Files That Must Not Be Modified
- `backend/app/modules/artha_anomaly_detection/*`
- `backend/app/modules/artha_connect/*`, `artha_sentinel/*`, `artha_scam_detection/*`, `artha_guard/*`
- `backend/app/core/rate_limit.py`
- `intelligence/features.py`

## 8. Implementation Gaps Addressed by Shadow Kit
- Keyed HMAC-SHA-256 pseudonymisation (`SHADOW_HASH_SECRET`) with key-version metadata.
- Signed/structured `ApprovalRecord` governance gate (`CONSENT_REQUIRED_OR_REVOKED`).
- Standalone Docker image, non-root execution, `:ro` input mount, and `no-new-privileges`.
- SHA-256 evidence integrity manifests, admin FastAPI endpoints, synthetic bank sample pilot, and 10 dedicated test suites.
