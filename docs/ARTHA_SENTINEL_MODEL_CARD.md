# ARTHA SENTINEL — Model Card (`artha_iforest_baseline`)

- **Model Name / Version:** `artha_iforest_baseline` / `iforest-0.1.0`
- **Algorithm:** `scikit-learn` `IsolationForest` (`n_estimators=100`, `contamination=0.05`) with `StandardScaler`
- **Feature Schema:** `feat-0.1.0` (10 numeric features derived from integer paise & temporal windows)
- **Training Data:** Synthetic Indian retail payment feature vectors (`synthetic_indian_retail_baseline_v1`), deterministic seed (`random_state=42`). Never trained on unauthorized customer records.
- **Artifact Integrity & Governance:** Every serialized model artifact is hashed with SHA-256, constrained to the trusted `_ARTIFACTS_DIR` storage root, and explicitly activated/rolled back via `POST /v1/risk/models/{model_version}/activate` (`analyst`/`admin` only). Non-finite (`NaN`/`Inf`) feature values are rejected.
- **Limitations:**
  - Trained on synthetic data only; synthetic performance does not represent live banking fraud performance.
  - Outputs an uncalibrated heuristic anomaly index (`0–100`), **not** a fraud probability.
- **Future Calibration Plan:** When authorized labelled Indian transaction datasets are available, evaluate PR-AUC, precision/recall by channel, and calibrate scores (e.g., isotonic/Platt calibration) with time-based out-of-sample splits.
