# ARTHA Model 1 — Model Card

**Model:** ARTHA Model 1 Scam Detection Engine (`m1-1.0.0`)  
**Components:** Deterministic URL/Message Rules (`m1-rules-2026.12`) + TF-IDF Logistic Regression (`m1-url-tfidf-v1`, `m1-msg-tfidf-v1`) + Threat-Intel Adapter (`SyntheticMockThreatIntelProvider` in dev)

- **Intended Use:** Assist individuals in inspecting suspicious URLs, SMS, WhatsApp text, and emails with explainable indicators and honest uncertainty.
- **Out-of-Scope / Unsupported:** Non-English & mixed-script messages (`hi`, `kn`, `mixed` return `INCONCLUSIVE`); automated blocking of unknown domains; claiming guaranteed safety (`NO_KNOWN_THREATS_DETECTED` != safe).
- **Training Data:** `40` synthetic URLs and `32` synthetic English messages (`datasets/scam_detection/`).
- **Limitations:** Synthetic training/evaluation corpus; no live external threat-intel feed configured; `.pkl` artefacts are not baked into the container image by default (`ml_status="synthetic_fallback"`).
