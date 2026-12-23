# ARTHA Historical Assessment Integrity & Explanations (Milestone 13.3)

**Verified By:** `tests/test_temporal_adversarial_and_three_stage.py` & `tests/test_temporal_detection_and_ablation.py`

---

## 1. Non-Destructive Append-Only Assessment Model

1. **Preserved Immediate Assessments:** Running `/v1/risk/assess/evolving` or `/v1/risk/assess/retrospective` creates a **new** `RiskAssessment` row (`3` total rows observed for `target_id` after Stage A + B + C), leaving the original `immediate` `RiskAssessment.score` and `assessed_at` untouched.
2. **Explicit Stage & Parent Provenance:** Every `RiskAssessmentDetailResponse` includes `assessment_stage`, `is_retrospective`, and `explanation_details` (`parent_immediate_assessment_id`, `when_occurred_utc`, `when_occurred_ist`, `rules_triggered`, `contributing_transaction_ids`).
3. **Audit Completeness:** Each stage records its own distinct `AuditEvent` (`sentinel.risk_assessed`, `sentinel.evolving_assessed`, `sentinel.retrospective_assessed` — `3` verified audit events for the 3 assessments).
4. **ALERT Correlation & Escalation:** Ingesting immediate and retrospective assessments into `/v1/alerts/ingest/sentinel` correlates into 1 `Alert` with 2 `AlertSourceReference` rows, supports analyst escalation (`ESCALATED`) with `AlertEscalation` history, and never silently reopens a `DISMISSED` alert.
