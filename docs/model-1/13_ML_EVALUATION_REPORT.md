# Model 1 — ML Evaluation Report (Synthetic Hold-Out Split)

**Evaluated By:** `app.modules.artha_scam_detection.ml.train_and_eval`  
**Random Seed:** `42` | **Feature Schema:** `m1-feat-v1` | **Environment:** `scikit-learn 1.9.1`, `numpy 2.4.6`

---

## 1. URL Baselines (Held-Out Test Split: `12` samples — `6` benign, `6` malicious)

| Model | Precision | Recall | F1 | MCC | PR-AUC | FPR | FNR | Mean Latency (ms) | Confusion Matrix (TN, FP, FN, TP) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| `url_logreg` | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 0.0000 | 0.0000 | 0.1605 | TN=6, FP=0, FN=0, TP=6 |
| `url_rf` | 0.7500 | 1.0000 | 0.8571 | 0.7071 | 1.0000 | 0.3333 | 0.0000 | 0.7279 | TN=4, FP=2, FN=0, TP=6 |

**Selection:** `url_logreg` outperformed `url_rf` on Precision (`1.0` vs `0.75`), MCC (`1.0` vs `0.7071`), and latency (`0.16ms` vs `0.73ms`).

---

## 2. Message Baselines (Held-Out Test Split: `10` samples — `5` benign, `5` scam)

| Model | Precision | Recall | F1 | MCC | PR-AUC | FPR | FNR | Mean Latency (ms) | Confusion Matrix (TN, FP, FN, TP) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| `msg_logreg` | 0.8000 | 0.8000 | 0.8000 | 0.6000 | 0.8767 | 0.2000 | 0.2000 | 0.3103 | TN=4, FP=1, FN=1, TP=4 |
| `msg_linear_svm_calibrated` | 0.8000 | 0.8000 | 0.8000 | 0.6000 | 0.8767 | 0.2000 | 0.2000 | 0.6516 | TN=4, FP=1, FN=1, TP=4 |

**Selection:** `msg_logreg` matched `msg_linear_svm_calibrated` on all accuracy metrics with ~2× lower latency (`0.31ms` vs `0.65ms`).

> **Scope Warning:** All metrics above were measured on small synthetic hold-out splits (`12` URLs, `10` messages). They establish pipeline reproducibility only and **must not** be presented as real-world production accuracy.
