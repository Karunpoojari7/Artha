# Model 1 — Dataset Catalog

## 1. Datasets Currently Included in Repository
1. **`datasets/scam_detection/url_dataset.jsonl`**
   - **Original Source:** Internally authored synthetic URL dataset (`synthetic_benign_v1`, `synthetic_phish_v1`).
   - **Licence & Permitted Usage:** Internal ARTHA development & testing only.
   - **Collection Date:** `2026-12-25`.
   - **Label Definitions:** `0 = legitimate_url`, `1 = malicious_url`.
   - **Samples & Balance:** `40` deduplicated samples (`20` legitimate, `20` malicious; `0` missing values).
   - **Known Limitations:** Synthetic URLs only; does not represent live wild phishing distribution.

2. **`datasets/scam_detection/message_dataset.jsonl`**
   - **Original Source:** Internally authored synthetic English financial-scam/benign message dataset (`synthetic_msg_v1`).
   - **Licence & Permitted Usage:** Internal ARTHA development & testing only.
   - **Collection Date:** `2026-12-25`.
   - **Label Definitions:** `0 = legitimate_message`, `1 = scam_message`.
   - **Samples & Balance:** `32` deduplicated samples (`16` legitimate, `16` scam; `0` missing values).
   - **Known Limitations:** Small English-only synthetic set; cannot be cited as real-world smishing accuracy.

---

## 2. External Datasets — Status & Blockers
- **PhishTank / OpenPhish:** Not ingested in this offline environment; requires verifying current commercial/non-commercial licence terms and feed access credentials before ingestion.
- **UCI SMS Spam Collection:** Not relabelled as financial fraud. Spam (promotional ads) and financial phishing/smishing are distinct tasks and must not be conflated.
