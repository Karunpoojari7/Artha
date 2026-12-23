# ARTHA SENTINEL Detection Evaluation (Synthetic Pilot)

> **Scope Notice:** Evaluated on 45 synthetic transactions using deterministic rules (`heuristic_index >= 35` or `risk_level in {MEDIUM, HIGH, CRITICAL}`). Synthetic metrics do **not** claim real-world fraud accuracy, and heuristic scores are **not** fraud probabilities.

| Scenario | TP | FP | TN | FN | Precision | Recall | F1 |
|---|---|---|---|---|---|---|---|
| A — Mule Activity | 5 | 0 | 3 | 2 | 1.00 | 0.71 | 0.83 |
| B — Layered Money Trail | 5 | 0 | 2 | 2 | 1.00 | 0.71 | 0.83 |
| C — Account Takeover | 3 | 0 | 4 | 1 | 1.00 | 0.75 | 0.86 |
| D — Merchant Anomalies | 3 | 0 | 3 | 2 | 1.00 | 0.60 | 0.75 |
| E — Benign Activity | 0 | 0 | 10 | 0 | 1.00 | 1.00 | 1.00 |
| **Overall (45 Txs)** | **16** | **0** | **22** | **7** | **1.00** | **0.70** | **0.82** |

- **Observation**: Zero false positives across all 22 benign transactions (including Scenario E's salary NEFT and legitimate high-value rent). False negatives (`FN=7`) occur on the first 1–2 transactions of a burst before causal sliding-window thresholds (`>=3` events) are reached.
- **ML Anomaly Note**: Isolation Forest baseline requires sufficient synthetic/historical training samples and acts only as an advisory signal alongside rules.
