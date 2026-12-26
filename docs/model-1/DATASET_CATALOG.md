# ARTHA Model 1 — Dataset Catalog

**Date:** 2026-12-26

---

## 1. Datasets Currently Present in Repository

| Dataset | Source | Licence & Usage | Collection Date | Labels | Samples (Dedup) | Balance | Missing / Duplicates | Limitations |
|---|---|---|---|---|---|---|---|---|
| `datasets/scam_detection/url_dataset.jsonl` | Internally authored (`synthetic_benign_v1`, `synthetic_phish_v1`) | Internal ARTHA dev & test only | `2026-12-25` | `0=legitimate_url`, `1=malicious_url` | `40` | `20` benign, `20` malicious | `0` missing, `0` duplicates | Synthetic only; does not represent wild phishing distribution |
| `datasets/scam_detection/message_dataset.jsonl` | Internally authored (`synthetic_msg_v1`) | Internal ARTHA dev & test only | `2026-12-25` | `0=legitimate_message`, `1=scam_message` | `32` | `16` benign, `16` scam | `0` missing, `0` duplicates | Small English-only synthetic set; cannot be cited as real-world smishing accuracy |

## 2. External Research Datasets (Evaluated Status)
- **PhishTank:** Not ingested offline; requires feed registration and commercial usage verification.
- **OpenPhish:** Not ingested offline; commercial feed licence required for production use.
- **UCI SMS Spam Collection:** Intentionally **not** relabelled as financial fraud—promotional spam and financial smishing/phishing are distinct label taxonomies.
