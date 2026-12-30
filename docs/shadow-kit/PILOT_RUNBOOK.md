# ARTHA Zero-Downtime Shadow Kit — 14-Day Pilot Runbook

## Day 1: Environment & Governance Setup
1. Configure `SHADOW_HASH_SECRET` and `SHADOW_ADMIN_TOKEN` in `shadow-kit/.env`.
2. Run `validate_environment.py` to confirm secrets and directories are ready.
3. Verify `ApprovalRecord` dates, scope (`model2_shadow_replay`), and retention deadline.

## Days 2–12: Offline Replay & Diagnostics
1. Validate dataset schema via `POST /api/v1/datasets/validate` or `run_offline_replay.py`.
2. Inspect `executive_summary.json` for:
   - Baseline readiness (`READY`, `BUILDING`, `INSUFFICIENT_DATA`, `STALE`).
   - Classification distribution & alert volume by direction/category.
   - `direction_diagnostics` (debit vs. credit medians).
   - Latency (`p50`, `p95`, `p99`) and throughput.

## Days 13–14: Evidence Verification & Decommission
1. Run `verify_evidence.py --eval-dir shadow-kit/output/<evaluation_id>` to verify `manifest.json` SHA-256 hashes.
2. Share `bank_pilot_brief.md` and `executive_summary.json` with the bank's SOC/CISO team.
3. Securely remove `local_data/` exports and rotate/discard pilot secrets.
