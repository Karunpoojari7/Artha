# ARTHA Model 2 — Out-of-Band Shadow Evaluation Kit (`shadow-kit`)

> **Mandatory Non-Fraud & Safety Disclaimer:**
> Read-only shadow evaluation on provided real-world anonymized data; no live traffic blocked.
> Behavioral anomalies are statistical deviations from personal baselines and **never** represent confirmed fraud.
> `NORMAL` is **never** guaranteed safe. User/analyst feedback is audited-only with zero auto-tuning.

---

## 1. 5-Minute Quickstart

1. Place an anonymized/pseudonymized real-world transaction export (CSV, JSONL, or Parquet) under `shadow-kit/local_data/` (gitignored).
2. Set required environment variables (never commit secrets):
   ```powershell
   $env:SHADOW_HASH_SALT = "<your-high-entropy-salt>"
   $env:SHADOW_INPUT_PATH = "D:\Artha\ARTHA-Platform\shadow-kit\local_data\export.csv"
   ```
3. Run the isolated causal shadow replay using ARTHA's `statistical_behavioral_v1` (`m2-1.0.0`):
   ```powershell
   $env:PYTHONPATH = "D:\Artha\ARTHA-Platform\backend;D:\Artha\ARTHA-Platform"
   .\backend\.venv\Scripts\python.exe -m shadow_kit.engine.shadow_runner --input $env:SHADOW_INPUT_PATH --mapping shadow-kit/mappings/generic_bank_csv.example.json --out-dir shadow-kit/outputs
   ```
   *(Or run via `shadow-kit/docker-compose.shadow.yml` with read-only `:ro` input mount and zero access to production PostgreSQL.)*

---

## 2. Data-Handling & Anonymization Checklist
- Strip or pre-hash direct PII (customer names, PAN, Aadhaar, phone numbers, email addresses, free-text remarks) before placing files in `local_data/`.
- `canonical_mapper.py` applies salted SHA-256 pseudonymization (`SHADOW_HASH_SALT`) to `user_ref`, `account_ref`, and `beneficiary_ref`, and **fails closed** if `SHADOW_HASH_SALT` is missing when `raw_ids_enabled=true`.
- Records without active consent (`consent_active != true`) are rejected (`CONSENT_REQUIRED_OR_REVOKED`).
- Malformed rows are quarantined as counts only; raw row payloads and PII are never logged.

---

## 3. DPDP & India-Residency Notes
- Designed for local/in-country execution with zero outbound network calls (`network_mode: none` in Docker shadow mode).
- Outputs (`outputs/executive_summary.json`, `outputs/evidence_bundle.jsonl`, `outputs/bank_pilot_brief.md`) contain only pseudonymized identifiers, indicator codes, baseline states, and aggregate metrics.
- Never writes to ARTHA's production PostgreSQL database or core ledgers.
