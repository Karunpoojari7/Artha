# Model 1 — Infrastructure Implementation (`artha_scam_detection`)

## 1. Module Structure
- Location: `backend/app/modules/artha_scam_detection/`
- Mounted on `v1_router` in `backend/app/main.py` at `/v1/scam-detection`.

## 2. Reused Infrastructure
- **Auth & Ownership:** `get_current_user` and `enforce_ownership(scan.user_id, current_user)` from `app.modules.artha_guard.dependencies`.
- **Rate Limiting:** `scam_scan_rate_limiter = DistributedRateLimiter(max_requests=30, window_seconds=60)` from `app.core.rate_limit` (Redis sliding window in staging/production, fail-closed `503` if Redis is unavailable).
- **Errors & Logging:** `ArthaError` from `app.core.errors` and `artha.scam_detection` logger inheriting `RedactingJsonFormatter` / `RedactingPlainFormatter`. Logs emit `scan_id`, `scan_type`, `analysis_status`, `risk_level`, `risk_score`, and truncated fingerprint only—never raw messages or unredacted PII.
- **Configuration (`backend/app/core/config.py`):**
  - `ARTHA_SCAM_MAX_URL_LENGTH` (default `2048`)
  - `ARTHA_SCAM_MAX_MESSAGE_LENGTH` (default `10000`)
  - `ARTHA_SCAM_MAX_URLS_PER_MESSAGE` (default `10`)
  - `ARTHA_SCAM_SCAN_RETENTION_DAYS` (default `90`)
  - `ARTHA_SCAM_THREAT_INTEL_ENABLED` (default `true`)
  - `ARTHA_SCAM_THREAT_INTEL_ALLOWED_HOSTS` (default `""`)
- **Health Check:** `GET /v1/scam-detection/health` reports module status, `engine_version`, `ruleset_version`, `ml_status`, `threat_intel_enabled`, and `retention_days`.
