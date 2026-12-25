# Model 1 — Unified Risk Engine (`risk_aggregator.py`)

## 1. Risk Categories
- `low`, `medium`, `high`, `critical`, `inconclusive`

## 2. Anti-Double-Counting & Policy (`RiskPolicy`)
- `deduplicate_and_prioritize()` keeps only the highest-weight evidence item per rule `code` and sorts deterministically by `(-severity_rank, -weight, code)`.
- Category group caps (`max_url_group_weight=65`, `max_message_group_weight=70`, `max_ml_contribution=22`) prevent score inflation from correlated signals.
- When deterministic rules already contribute `>= 30`, overlapping ML contribution is halved so ML does not double-count the same lexical evidence.
- **Confirmed Threat Intelligence Policy:** `threat_intel_matches > 0` enforces a floor of `75` (`critical`), regardless of low ML probability.
- **Conflict Detection:** Strong disagreement between ML and rules/intel sets `uncertainty_state="conflicting_signals"` and caps `confidence <= 0.58`.
- **Provider Outage / Insufficient Evidence:** Unavailable threat-intel sets `uncertainty_state="provider_degraded"`; sparse/short inputs with zero indicators return `risk_level="inconclusive"` and `uncertainty_state="insufficient_evidence"`.
