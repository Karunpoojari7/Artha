# ARTHA INTEL — SENTINEL Integration (Milestone 14)

**Endpoint:** `GET /v1/intel/sentinel/{assessment_id}/context`

---

## 1. Non-Mutating Context Enrichment

- Reads the authorized `RiskAssessment` and its `Transaction`, matching `IntelIndicator`s by counterparty/account within the actor's authorized scope.
- **Explicit Separation:** Returns `rule_output` (`score`, `score_type="heuristic_index"`, `risk_level`, `score_modified_by_intel=false`), `intelligence_context` (matched indicators with `epistemic_class` and `verification_status`), and `combined_explanation`.
- Never silently increases SENTINEL scores solely because an intelligence indicator exists.
