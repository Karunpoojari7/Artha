# ARTHA Model 2 — Stage 3: Synthetic Evaluation & Benchmark Report

> **Evaluation Disclaimer:** All datasets and metrics in this report are derived from a **purely synthetic benchmark** (`seed=42`, `12,285` transactions across `150` isolated synthetic users). They do **not** represent real customer transactions or confirmed fraud ground truth. The experimental Isolation Forest model is **isolated** and **not wired into production serving**.

---

## 1. Methodology & Leakage Controls

- **Dataset Generator:** [generate_model2_anomaly_dataset.py](file:///D:/Artha/ARTHA-Platform/scripts/generate_model2_anomaly_dataset.py)
- **Dataset Manifest:** [manifest.json](file:///D:/Artha/ARTHA-Platform/datasets/anomaly_detection/manifest.json)
- **Benchmark Script:** [run_model2_anomaly_benchmark.py](file:///D:/Artha/ARTHA-Platform/scripts/run_model2_anomaly_benchmark.py)
- **Strict Split Isolation:**
  - `train`: 90 users (`7,373` transactions) — used only to fit `StandardScaler` + experimental `IsolationForest`.
  - `validation`: 30 users (`2,454` transactions) — used only to tune the experimental `IsolationForest` decision threshold (maximizing validation F1).
  - `test`: 30 held-out users (`2,458` transactions) — untouched until final evaluation (`8.79%` overall dataset anomalous prevalence; `216` anomalous and `2,242` normal/edge in test).
- **Strict Causality:** Every transaction is evaluated using `is_causal_prior_transaction` (`occurred_at < target.occurred_at`, with deterministic UUID tie-breaking `str(tx.id) < str(target.id)` for equal timestamps and target self-exclusion).

---

## 2. Held-Out Test Results (`n = 2,458`)

| Model | TP | FP | TN | FN | Precision | Recall | F1 | FPR | FNR | Latency p50 / p95 / p99 (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| **Production:** `statistical_behavioral_v1` (`m2-1.0.0`) | 206 | 81 | 2161 | 10 | **0.7178** | **0.9537** | **0.8191** | **0.0361** | **0.0463** | **0.4777 / 1.0353 / 1.8123** |
| **Experimental:** Isolation Forest (`n_estimators=150`, isolated) | 201 | 100 | 2142 | 15 | 0.6678 | 0.9306 | 0.7776 | 0.0446 | 0.0694 | 16.8445 / 23.4114 / 30.5142 |

### Production Classification Distribution (`statistical_behavioral_v1`)
- `NORMAL`: `2,027`
- `ANOMALOUS`: `233`
- `HIGHLY_ANOMALOUS`: `54`
- `INSUFFICIENT_DATA`: `144` (`5.86%` of held-out test transactions; primarily sparse-history new users and the first 5 transactions of regular users)

### Per-Category Indicator Recall (Production)
- `amount`: `54 / 54` (`1.0000`)
- `behavioral`: `27 / 27` (`1.0000`)
- `beneficiary`: `54 / 54` (`1.0000`)
- `frequency`: `27 / 27` (`1.0000`)
- `relationship`: `27 / 27` (`1.0000`)
- `timing`: `27 / 27` (`1.0000`)

---

## 3. Error Analysis (FP / FN Breakdown)

Full per-transaction error log: [error_analysis_fp_fn.csv](file:///D:/Artha/ARTHA-Platform/datasets/anomaly_detection/results/error_analysis_fp_fn.csv) (`91` total errors on `2,458` test transactions).

1. **False Positives (`81` cases):**
   - Driven by `normal_salary` and `edge_irregular_income_bonus` (`credit` transactions at 6x–12x the user's debit-dominated median), which trigger `ANOM-AMT-001` (weight `30.00` -> `ANOMALOUS`) and occasionally `ANOM-BEH-001` when `IMPS` is unseen.
   - **Actionable insight for future tuning:** Separate `credit` vs. `debit` baselines (or attenuate `ANOM-AMT-001` on recurring/expected `credit` inflows) without weakening debit anomaly sensitivity.
2. **False Negatives (`10` cases):**
   - Driven by `anom_new_beneficiary_high` for higher-median users (`250,000` paise median), where a `600,000` paise transfer (`2.4x` median) triggers `ANOM-BEN-001` (`18.00`) or `ANOM-BEN-002` (`24.00`)—just below the `25.00` `ANOMALOUS` threshold.

---

## 4. Machine-Readable Artifacts & Visual Charts

- [benchmark_summary.json](file:///D:/Artha/ARTHA-Platform/datasets/anomaly_detection/results/benchmark_summary.json)
- [benchmark_comparison.csv](file:///D:/Artha/ARTHA-Platform/datasets/anomaly_detection/results/benchmark_comparison.csv)
- [per_category_metrics.csv](file:///D:/Artha/ARTHA-Platform/datasets/anomaly_detection/results/per_category_metrics.csv)
- [error_analysis_fp_fn.csv](file:///D:/Artha/ARTHA-Platform/datasets/anomaly_detection/results/error_analysis_fp_fn.csv)
- [confusion_matrices.svg](file:///D:/Artha/ARTHA-Platform/datasets/anomaly_detection/results/confusion_matrices.svg)
- [model2_comparison_charts.svg](file:///D:/Artha/ARTHA-Platform/datasets/anomaly_detection/results/model2_comparison_charts.svg)

---

## 5. Limitations & Conclusion

- **Synthetic Data Limitation:** Patterns reflect engineered behavioral distributions rather than real-world banking fraud or customer disputes.
- **Decision:** `statistical_behavioral_v1` (`m2-1.0.0`) outperforms the experimental Isolation Forest on **Precision** (`0.7178` vs `0.6678`), **Recall** (`0.9537` vs `0.9306`), **F1** (`0.8191` vs `0.7776`), **FPR** (`0.0361` vs `0.0446`), and **p95 Latency** (`1.04 ms` vs `23.41 ms`), while providing full human-readable indicator explanations. Isolation Forest remains **disabled** in production.
