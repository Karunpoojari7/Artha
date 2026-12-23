# ARTHA Platform — Synthetic End-to-End Demonstration Guide

## 1. Dataset (`datasets/synthetic/artha_e2e_scenario.csv`)
8 deterministic synthetic Indian payment transactions (UPI, POS, NEFT, IMPS), including a ₹85,000 late-night IMPS credit (`E2E_TX_006`) followed within 8 minutes by a ₹75,000 UPI debit (`E2E_TX_007`) and ₹9,500 follow-up (`E2E_TX_008`) to `suspect_mule_99@okaxis`.

## 2. Execution
```powershell
cd d:\Artha\ARTHA-Platform\backend
.\.venv\Scripts\python.exe -m pytest -v ../tests/integration/test_artha_end_to_end.py
```

## 3. Expected Outcomes
1. CSV imports all 8 rows cleanly (`E2E_TX_007` = `7500000` paise); re-import deduplicates all 8 rows.
2. SENTINEL flags `E2E_TX_007` with `VAL-001`, `VAL-002`, `FM-001`, and `TIME-001` plus `iforest-e2e-0.1` (`advisory only`).
3. TRACE links `suspect_mule_99@okaxis` to the account and `E2E_TX_007`.
4. ALERT correlates SENTINEL + TRACE findings into a single open alert.
5. RESPONSE creates a case, links evidence with SHA-256 + custody events, records a finding, closes with `suspicious_activity_identified`, and generates a report with `1930` / `cybercrime.gov.in` guidance.

## 4. Limitations
- Uses synthetic data only; does not establish real-world fraud detection accuracy.
- Verified on isolated SQLite; live PostgreSQL verification is pending Docker Desktop startup.
