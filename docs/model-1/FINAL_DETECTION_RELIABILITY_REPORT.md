# ARTHA Model 1 — Final Detection Reliability Report

**Date:** 2026-12-26

---

## 1. Datasets, Licences & Methodology
- **Datasets Used:** `datasets/scam_detection/url_dataset.jsonl` (`40` deduplicated synthetic URLs: `20` benign, `20` malicious) and `datasets/scam_detection/message_dataset.jsonl` (`32` deduplicated synthetic English messages: `16` benign, `16` scam).
- **Licences:** Internal ARTHA development & testing only. External feeds (PhishTank, OpenPhish, Google Web Risk) are not ingested/configured offline.
- **Methodology:** Deduplicated stratified hold-out split (`70/30`, `RANDOM_SEED=42`), evaluated without tuning on the test split.

## 2. Measured Performance (Synthetic Hold-Out Only)
- **URL Detection (`url_logreg`, `n=12`):** Precision `1.0000`, Recall `1.0000`, F1 `1.0000`, MCC `1.0000`, PR-AUC `1.0000`, Brier `0.1626`, FPR `0.0000`, FNR `0.0000`, Latency `0.0980 ms`.
- **Message Detection (`msg_logreg`, `n=10`):** Precision `0.8000`, Recall `0.8000`, F1 `0.8000`, MCC `0.6000`, PR-AUC `0.8767`, Brier `0.2018`, FPR `0.2000`, FNR `0.2000`, Latency `0.0919 ms`.
- **Language-Specific Performance:** English (`en`) evaluated on `10` synthetic hold-out messages; Hindi (`hi`), Kannada (`kn`), and mixed-script (`mixed`) remain unsupported and return `INCONCLUSIVE`.

## 3. Component Status & Limitations
- **Threat-Intelligence Provider:** `mock` (`SyntheticMockThreatIntelProvider`, `is_synthetic=True`). No live external API credentials configured.
- **ML Model Status:** `synthetic_fallback` in fresh container (`ready` when `.artha_models/model_1/*.pkl` are mounted/persisted).
- **Controlled Testing Readiness:** **Ready for controlled internal synthetic-data testing** (explicit 4-state `classification`, offline URL analysis, PII redaction, honest uncertainty, and regression tests verified). **Not ready for external production deployment** until real licensed phishing/smishing datasets and a live commercial threat-intelligence feed (e.g. Google Web Risk) are integrated and independently evaluated.
