# ARTHA INTEL — Scoring Methodology (`intel-score-v1.0`)

## 1. Score Semantics
`intel_score` (0–100) is an **investigative lead priority indicator**. It is **not** a calibrated probability of fraud, does not replace SENTINEL's `RiskAssessment.score`, and does not assert criminal intent.

## 2. Deterministic Formula
- `base_pattern_weight` (15–35 depending on pattern)
- `evidence_volume_bonus` = `min(unique_transaction_count * 4, 20)`
- `cross_module_corroboration_bonus` = `min(corroborated_modules_count * 10, 25)` (distinct modules among SENTINEL, TRACE, ALERT, RESPONSE)
- `deduplicated_exposure_bonus` = `20` (>= INR 100k), `12` (>= INR 25k), `6` (>= INR 5k), `0` otherwise
- Bounded to `[0, 100]`.

## 3. Limitations
- Synthetic test datasets do not establish real-world precision/recall.
- Thresholds are heuristic starting points requiring domain calibration per institution.
