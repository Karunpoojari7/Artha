# ARTHA SENTINEL — Architecture

**Engine Version:** `sentinel-0.1.0`  
**Status:** Implemented (Synthetic & Statement-Import Baseline)

## 1. Purpose
ARTHA SENTINEL analyzes authorized transactions ingested by ARTHA CONNECT to surface potentially suspicious patterns, explainable risk findings, and traceable transaction evidence references.

## 2. Pipeline Stages
1. **Authorization & Ownership Check:** `assess_transaction` verifies authenticated identity via ARTHA GUARD and enforces account ownership (`enforce_ownership`) before reading any transaction history.
2. **Feature Engineering (`intelligence/features.py`):** Extracts `feat-0.1.0` features in integer paise / `Decimal` using **only** prior account transactions with `occurred_at <= target.occurred_at` and `id != target.id` to prevent future-data leakage and target self-inclusion. Equal-timestamp peers are deterministically included as concurrent context.
3. **Deterministic Rule Engine (`intelligence/rules.py`):** Evaluates 10 versioned rules (`rules-0.1.0`) across Velocity, Value, Counterparty, Fund Movement, and Behavioral Time categories.
4. **Baseline Anomaly Model (`intelligence/anomaly.py`):** Scores the feature vector using a SHA-256-verified `IsolationForest` artifact when registered in `ml_model_versions`.
5. **Explainable Assessment & Persistence:** Persists `RiskAssessment`, `DetectionFinding`, and `AssessmentEvidenceRef` records, and logs `sentinel.risk_assessed` in `audit_events`.
