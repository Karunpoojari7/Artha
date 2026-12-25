# ARTHA Model 1 — Stage 10 Correction Log

| Defect ID | Severity | Component | Defect Found | Correction Applied |
| :--- | :--- | :--- | :--- | :--- |
| `M1-DEF-01` | Medium | `service.py` (`get_scan_detail`) | Reconstructed `ScamScanResponse` from DB omitted `reason_codes` and `uncertainty_statement` | Populated `reason_codes` from persisted `ScamScanIndicator` rows and reconstructed `uncertainty_statement` via `build_uncertainty_statement()` |
| `M1-DEF-02` | Low | `service.py` (`analyze_message_scan`) | Unsupported-language messages still executed `extract_indicators()` and URL threat-intel loops before returning `unsupported_language` | Short-circuited immediately after `analyze_message_text()` when `language_supported=False` |
| `M1-DEF-03` | Low | `router.py` | Duplicated endpoint bodies between `/v1/scam-detection/*` and `/v1/scam-analysis/*` | Extracted shared helpers `_run_url_scan`, `_run_message_scan`, `_run_combined_scan`, and `_run_feedback` |
