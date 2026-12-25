# ARTHA Model 1 — Requirements Traceability Matrix

| Req ID | Expected Behaviour | Actual Implementation | Relevant File(s) | Test Evidence | Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `M1-REQ-01` | Offline URL parsing, IDNA, eTLD+1, encoding, no blind fetch | `normalize_url`, `split_registrable_domain`, `analyze_url_lexical` | `url_normalizer.py`, `url_lexical.py` | `test_scam_detection_url.py`, `test_scam_detection_url_corpus.py` | PASS |
| `M1-REQ-02` | Message normalisation, PII redaction, context-aware scam rules | `analyze_message_text`, `redact_sensitive_message_text`, `extract_indicators` | `message_analyzer.py`, `indicator_extractor.py` | `test_scam_detection_message.py`, `test_scam_detection_message_corpus.py` | PASS |
| `M1-REQ-03` | Language detection & unsupported-language handling | `detect_message_language` (`en` supported; `hi`/`kn` marked unsupported) | `message_analyzer.py`, `service.py` | `test_scam_detection_message_corpus.py` | PASS |
| `M1-REQ-04` | Reproducible ML baselines & safe artefact loading | `train_and_evaluate_all`, `load_model_artifact`, `score_url_ml`, `score_message_ml` | `ml/train_and_eval.py`, `ml_classifier.py` | `test_scam_detection_ml.py` | PASS (Synthetic Only) |
| `M1-REQ-05` | Threat-intel abstraction, SSRF/DNS-rebinding, TTL cache, fallback | `ScamThreatIntelProvider`, `HttpThreatIntelProvider`, `check_url_threat_intel` | `threat_intel_adapter.py`, `artha_intel/provider.py` | `test_scam_detection_threat_intel.py`, `test_scam_detection_stage09_qa.py` | PASS (Mock/Transport) |
| `M1-REQ-06` | Unified risk aggregation, anti-double-counting & explanations | `RiskPolicy`, `aggregate_risk`, `build_explanation_and_actions` | `risk_aggregator.py`, `explainer.py` | `test_scam_detection_risk_engine.py` | PASS |
| `M1-REQ-07` | DB models, migrations `0015`–`0016`, auth, IDOR, rate limit, audit | `ScamScan`, `ScamScanIndicator`, `ScamScanFeedback`, `ScamModelVersion`, `scam_analysis_router` | `models/base.py`, `0015*`, `0016*`, `router.py`, `service.py` | `test_scam_detection_infra.py`, `test_scam_analysis_stage08.py` | PASS |
| `M1-REQ-08` | Next.js & Flutter integration without green "Safe" claims | `/scam-detector` (`apps/web`), `ScamDetectorScreen` (`apps/mobile`) | `scam-detector/page.tsx`, `scam_detector_screen.dart` | `scam_detector.test.tsx`, `scam_detector_test.dart` | PASS |
