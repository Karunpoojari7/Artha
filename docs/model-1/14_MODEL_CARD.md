# Model Card — ARTHA Model 1 Baselines (`m1-url-tfidf-v1` & `m1-msg-tfidf-v1`)

- **Model Details:** Lightweight `scikit-learn` TF-IDF + `LogisticRegression` classifiers integrated alongside deterministic rules and threat-intel matching in `artha_scam_detection`.
- **Intended Use:** Assistive risk signal for URL phishing and English digital-message scam triage in ARTHA Web & Mobile. Not an autonomous blocking engine.
- **Out-of-Scope / Unsupported Uses:** Non-English messages (Kannada/Hindi return `unsupported_language`), automated blocking without user/analyst confirmation, or claiming real-world accuracy prior to external dataset benchmarking.
- **Ethical & Privacy Considerations:** Raw OTPs, PINs, PAN, Aadhaar, and account numbers are masked before storage/logging; arbitrary user URLs are never fetched by the backend.
- **Limitations:** Trained on small synthetic corpora (`40` URLs, `32` messages); real-world external phishing/smishing feeds (PhishTank, OpenPhish, verified smishing corpora) remain pending licensing and ingestion.
