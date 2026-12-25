# Model 1 — ML Training & Pipeline Architecture

## 1. Reproducible Training Script
- **Script:** `backend/app/modules/artha_scam_detection/ml/train_and_eval.py`
- **Command:** `.\backend\.venv\Scripts\python.exe -m app.modules.artha_scam_detection.ml.train_and_eval`
- **Random Seed:** `42`
- **Feature Schema Version:** `m1-feat-v1`
- **Package Versions Recorded in `metadata.json`:** `scikit-learn 1.9.1`, `numpy 2.4.6`

## 2. Leakage Prevention
- Exact-string deduplication (`_load_jsonl_dedup`) is executed **before** `train_test_split`.
- Stratified `70% / 30%` train/hold-out test split (`random_state=42`).
- Held-out test split is never used for fitting or hyperparameter tuning.

## 3. Model Baselines Compared
- **URL:** `TfidfVectorizer(char_wb, 3-5)` + `LogisticRegression` vs. `RandomForestClassifier(n_estimators=100)`.
- **Message:** `TfidfVectorizer(1-2)` + `LogisticRegression` vs. `CalibratedClassifierCV(LinearSVC, cv=3, method="sigmoid")`.

## 4. Artefact Loading & Failure Handling
- Artefacts (`url_logreg_v1.pkl`, `msg_logreg_v1.pkl`, `metadata.json`) are saved to `backend/.artha_models/model_1/` (gitignored).
- `load_model_artifact()` catches `OSError`/`UnpicklingError`/`EOFError` and falls back safely without crashing the API; confirmed threat-intelligence matches always take precedence over ML scores.
