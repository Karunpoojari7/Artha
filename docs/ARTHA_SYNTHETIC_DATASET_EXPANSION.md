# ARTHA Synthetic Dataset Expansion (`datasets/pilot_expanded/`)

**Generator:** `scripts/generate_expanded_pilot_datasets.py` (`seed=20261223`)  
**Total Transactions:** **550** (`275` tuning + `275` independent holdout)

| Scenario | Tuning (Benign / Suspicious) | Holdout (Benign / Suspicious) | Total |
|---|---|---|---|
| A — Mule Account Activity | 25 / 30 (55) | 25 / 30 (55) | 110 |
| B — Layered Money Trail | 20 / 35 (55) | 20 / 35 (55) | 110 |
| C — Account Takeover (+ `synthetic_auth_events`) | 25 / 25 (50) | 25 / 25 (50) | 100 |
| D — Merchant & Payment Anomalies | 20 / 30 (50) | 20 / 30 (50) | 100 |
| E — Benign Activity (salary, rent, SIP, retail) | 65 / 0 (65) | 65 / 0 (65) | 130 |
| **Total** | **155 / 120 (275)** | **155 / 120 (275)** | **550** |
