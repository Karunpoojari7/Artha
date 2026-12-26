# ARTHA Model 1 — Accuracy & Reliability Baseline Report

**Date:** 2026-12-26  
**Audited Scope:** `backend/app/modules/artha_scam_detection/`, `datasets/scam_detection/`, `.artha_models/model_1/`

---

## 1. Baseline Findings (Before Phase 2–9 Corrections)
1. **Small Synthetic Datasets:** `url_dataset.jsonl` contained `40` synthetic URLs and `message_dataset.jsonl` contained `32` synthetic English messages (`0` external wild phishing/smishing datasets ingested).
2. **Missing Serialized Model Artefacts:** `.artha_models/model_1/` contained no `.pkl` files on disk; `ml_classifier.py` fell back to fitting in-memory pipelines on `20` URLs / `16` messages.
3. **Hardcoded Health Readiness:** `scam_detection_health()` returned `ml_status="ready"` without inspecting whether `.pkl` artefacts actually existed or loaded.
4. **Missing Explicit 4-State Classification:** API responses returned `risk_level` (`low | medium | high | critical | inconclusive`) without explicit `classification` (`MALICIOUS | SUSPICIOUS | NO_KNOWN_THREATS_DETECTED | INCONCLUSIVE`).
5. **URL & Message Gaps:** `url_lexical.py` lacked open-redirect parameter detection (`?redirect=`, `?next=`, etc.); `message_analyzer.py` lacked mixed-script detection (`mixed` when Latin + Devanagari/Kannada co-occur).
6. **Evaluation Metrics Gaps:** `train_and_eval.py` lacked `accuracy` and `brier_score` calibration metrics.

## 2. Corrections Implemented
- Added `check_ml_health()` in `ml_classifier.py` and wired it into `GET /v1/scam-detection/health` & `/v1/scam-analysis/health` (honestly reporting `synthetic_fallback` when `.pkl` artefacts are absent on disk).
- Added `REDIRECT_PARAM_MANIPULATION` in `url_lexical.py` (and caught/fixed an initial `norm.path_redacted` `AttributeError` during live adversarial testing).
- Added `mixed` script detection (`language_supported=False`) in `message_analyzer.py`.
- Added `classification` (`MALICIOUS | SUSPICIOUS | NO_KNOWN_THREATS_DETECTED | INCONCLUSIVE`) to `AggregatedRisk`, `ScamScanResponse`, Web (`AnalysisResultCard.tsx`), and Mobile (`scam_result_screen.dart`).
- Added `accuracy` and `brier_score` to `train_and_eval.py`.
