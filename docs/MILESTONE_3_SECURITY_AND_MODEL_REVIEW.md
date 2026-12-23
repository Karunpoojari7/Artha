# ARTHA SENTINEL — Milestone 3 Security, Feature & ML Validation Review

**Review Date:** 2026-12-23  
**Reviewed Scope:** `intelligence/` (`features.py`, `rules.py`, `anomaly.py`) and `backend/app/modules/artha_sentinel/` (`schemas.py`, `service.py`, `router.py`, `0004_artha_sentinel.py`).

## 1. Findings & Resolutions

| ID | Severity | Area | Finding | Resolution |
|---|---|---|---|---|
| S-01 | High | Model Governance | `service.py` read `active_model.artifact_path` without verifying containment inside the trusted `_ARTIFACTS_DIR` root. | Added `artifact_path.resolve().is_relative_to(_ARTIFACTS_DIR.resolve())` containment check before reading any model artifact. |
| S-02 | Medium | Rule Engine | `evaluate_deterministic_rules` hardcoded numeric thresholds instead of reading configurable thresholds from `RULE_CATALOG` / overrides. | Added `thresholds_override` support defaulting to `RULE_CATALOG` thresholds so thresholds are configurable without editing rule logic. |
| S-03 | Medium | Risk Scoring | Correlated rules in the same category (e.g. `VEL-001` + `VEL-002`, `FM-001` + `FM-002`) summed at 100% weight. | Implemented `_aggregate_rule_score` with per-category dampening (`max + 0.5 * sum(rest)`), capped at `100.00`. |
| S-04 | Medium | ML Input Validation | `train_baseline_isolation_forest` and `score_with_isolation_forest` did not explicitly reject `NaN`/`Inf` arrays. | Added `np.isfinite(...).all()` validation in both training and inference. |
| S-05 | Low | Model Lifecycle | No explicit endpoint existed for analyst/admin rollback to a previously registered model version. | Added `POST /v1/risk/models/{model_version}/activate` (`require_roles("analyst", "admin")`, audited as `sentinel.model_activated`). |

## 2. Implementation Correctness vs. Fraud Effectiveness
- **Implementation Correctness:** Verified via unit and integration tests that target transactions are excluded from their own baselines, future transactions cannot leak into features, monetary calculations use `int` paise / `Decimal`, model artifacts are SHA-256 and path-verified, and ownership/RBAC is enforced on all `/v1/risk/*` endpoints.
- **Synthetic Test Performance vs. Real-World Effectiveness:** Current tests use synthetic Indian payment scenarios only. Synthetic behavior does **not** establish real-world fraud precision, recall, or false-positive rates; live-world effectiveness and score calibration remain unvalidated until authorized Indian transaction datasets are evaluated.

## 3. PostgreSQL Verification Status
- **Status:** **Pending live PostgreSQL execution** (Docker Desktop daemon is stopped on this host). Verified on isolated SQLite (`alembic upgrade head` / `downgrade base` / `upgrade head` and full `pytest` suite).
