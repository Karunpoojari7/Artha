# ARTHA SENTINEL — Risk Scoring Semantics

- **Score Type:** `heuristic_index` (`0.00` to `100.00`).
- **Combination Formula:**
  - `rule_score = min(100.00, sum(rule_contributions))`
  - When an active ML baseline model is registered: `score = min(100.00, 0.70 * rule_score + 0.30 * ml_anomaly_index)`
  - When no ML model is registered: `score = rule_score`
- **Risk Levels:** `minimal` (`0`), `low` (`0.01–34.99`), `medium` (`35.00–69.99`), `high` (`70.00–100.00`).
- **Advisory Guarantee:** Every assessment explicitly states that the score is advisory only, is not a calibrated probability of fraud, and is not a confirmed fraud finding.
