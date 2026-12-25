# Model 1 — Data Model (`artha_scam_detection`)

**Alembic Revisions:**
- `0015_artha_scam_detection` (initial `scam_scans`, `scam_scan_indicators`, `scam_scan_feedback`)
- `0016_scam_versions_retention` (`scam_model_versions` + `analysis_status`, `model_version`, `ruleset_version`, `retention_expires_at` on `scam_scans`)

---

## 1. Tables

### `scam_scans`
| Column | Type | Notes |
| :--- | :--- | :--- |
| `id` | `UUID` (PK) | Unique analysis ID |
| `user_id` | `UUID` (FK -> `users.id`, CASCADE) | Owner isolation key (indexed) |
| `scan_type` | `String(24)` | `url` \| `message` \| `combined` |
| `input_fingerprint` | `String(128)` | SHA-256 fingerprint of normalised input (indexed) |
| `normalized_host` | `String(255)` (nullable) | Canonical ASCII/punycode host |
| `redacted_preview` | `String(256)` (nullable) | Masked preview (<=240 chars); **never** raw OTP/PIN/PAN/Aadhaar/account numbers |
| `channel` | `String(32)` (nullable) | `sms`, `whatsapp`, `email`, etc. |
| `risk_score` | `Integer` | `0`–`100` |
| `risk_level` | `String(24)` | `low` \| `medium` \| `high` \| `critical` \| `indeterminate` |
| `analysis_status` | `String(32)` | `completed` \| `indeterminate` \| `degraded` |
| `confidence` | `Float` | `0.0`–`1.0` |
| `uncertainty_state` | `String(32)` | `sufficient_evidence` \| `insufficient_evidence` \| `provider_degraded` |
| `scam_category` | `String(64)` | Detected category or `unclassified` |
| `model_version` | `String(64)` | Engine version (e.g., `m1-1.0.0`) |
| `ruleset_version` | `String(64)` | Deterministic ruleset tag |
| `summary_explanation` | `Text` | Human-readable evidence summary |
| `recommended_actions_json` | `JSON` / `JSONB` | Safe next-action list |
| `model_info_json` | `JSON` / `JSONB` | URL/message sub-model versions and `ml_status` |
| `threat_intel_json` | `JSON` / `JSONB` | Provider check summary |
| `retention_expires_at` | `DateTime(tz)` (nullable) | Computed from `ARTHA_SCAM_SCAN_RETENTION_DAYS` (indexed) |
| `created_at` | `DateTime(tz)` | UTC creation timestamp (indexed) |

### `scam_scan_indicators`
- `id` (UUID PK), `scan_id` (FK -> `scam_scans.id` CASCADE), `code`, `category`, `severity`, `title`, `evidence` (masked), `weight`.

### `scam_model_versions`
- `id` (UUID PK), `engine_version`, `ruleset_version` (unique pair), `url_model_version`, `message_model_version`, `status`, `created_at`.

### `scam_scan_feedback`
- `id` (UUID PK), `scan_id` (FK -> `scam_scans.id` CASCADE), `user_id` (FK -> `users.id` CASCADE), `label`, `reason_code`, `notes_redacted` (masked), `created_at`.
