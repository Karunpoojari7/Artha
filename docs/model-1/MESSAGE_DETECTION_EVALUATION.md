# ARTHA Model 1 — Message Detection Evaluation

**Date:** 2026-12-26  
**Evaluator:** `app.modules.artha_scam_detection.ml.train_and_eval` (`RANDOM_SEED=42`, `scikit-learn 1.9.1`, `numpy 2.4.6`)  
**Hold-Out Split:** `10` deduplicated synthetic English messages (`5` benign, `5` scam; `22` train)

---

## 1. ML Baseline Metrics (Synthetic Hold-Out Split)

| Model | Accuracy | Precision | Recall | F1 | MCC | PR-AUC | Brier Score | FPR | FNR | Mean Latency (ms) | Confusion Matrix |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `msg_logreg` | 0.8000 | 0.8000 | 0.8000 | 0.8000 | 0.6000 | 0.8767 | 0.2018 | 0.2000 | 0.2000 | 0.0919 | TN=4, FP=1, FN=1, TP=4 |
| `msg_linear_svm_calibrated` | 0.8000 | 0.8000 | 0.8000 | 0.8000 | 0.6000 | 0.8767 | 0.1518 | 0.2000 | 0.2000 | 0.2356 | TN=4, FP=1, FN=1, TP=4 |

> **Honest Scope Note:** Evaluated on `10` synthetic English messages (`FPR=0.20`, `FNR=0.20`). Real-world smishing/WhatsApp performance requires a larger labelled dataset.

## 2. Language & Context Handling (`message_analyzer.py`)
- **English (`en`):** Supported with context-aware rules (e.g., `"Do not share OTP with anyone"` suppresses `OTP_PIN_SOLICITATION`).
- **Hindi (`hi`), Kannada (`kn`), Mixed-Script (`mixed`), Other:** Explicitly marked `language_supported=False` and classified as `INCONCLUSIVE` until separately evaluated on properly labelled datasets.
- **Embedded URLs:** Extracted and analysed offline via `normalize_url` + `analyze_url_lexical`.
