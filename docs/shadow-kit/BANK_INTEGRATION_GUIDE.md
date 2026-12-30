# ARTHA Zero-Downtime Shadow Kit — Bank Integration Guide

## 1. What the Bank Provides
1. An authorised CSV or JSONL transaction export placed in `shadow-kit/local_data/` (mounted `:ro` into Docker at `/app/local_data`).
2. A column-mapping JSON in `shadow-kit/config/` matching the export's exact headers (see `generic_bank_csv.example.json`).
3. A signed/approved `ApprovalRecord` JSON authorizing the evaluation scope (`model2_shadow_replay`), effective/expiry dates, and retention deadline.

## 2. Running the 14-Day Offline Replay
```powershell
cd D:\Artha\ARTHA-Platform
$env:SHADOW_HASH_SECRET = "<bank-pilot-hmac-secret>"
$env:PYTHONPATH = "D:\Artha\ARTHA-Platform\shadow-kit;D:\Artha\ARTHA-Platform\backend;D:\Artha\ARTHA-Platform"
.\backend\.venv\Scripts\python.exe shadow-kit/scripts/run_offline_replay.py `
  --input shadow-kit/local_data/bank_export.csv `
  --mapping shadow-kit/config/generic_bank_csv.example.json `
  --approval shadow-kit/local_data/approval.json `
  --out-dir shadow-kit/output
```

## 3. Outputs & Integrity Verification
Outputs are written to `shadow-kit/output/<evaluation_id>/`:
- `executive_summary.json`
- `evidence_bundle.jsonl`
- `bank_pilot_brief.md`
- `manifest.json` (SHA-256 checksums)

Verify integrity at any time:
```powershell
.\backend\.venv\Scripts\python.exe shadow-kit/scripts/verify_evidence.py --eval-dir shadow-kit/output/pilot_eval_001
```

## 4. Post-Pilot Data Removal
Delete source files from `shadow-kit/local_data/` and purge expired evaluation folders from `shadow-kit/output/` once the pilot concludes.
