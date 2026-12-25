# Model 1 — Backend API Integration (`scam_analysis_router`)

## 1. Registered Endpoints (`/v1/scam-analysis/*`)
- `POST /v1/scam-analysis/url` — Offline URL normalization, lexical rules, ML baseline, and allowlisted threat-intel lookup.
- `POST /v1/scam-analysis/message` — Language detection, PII redaction, context-aware message rules, embedded URL analysis, and ML baseline.
- `POST /v1/scam-analysis/combined` — Unified message + explicit URL correlation.
- `GET /v1/scam-analysis/history` — Paginated, owner-scoped (`current_user.id`) scan history.
- `POST /v1/scam-analysis/feedback` — Owner-scoped user/analyst ground-truth feedback (`scan_id`, `label`, `reason_code`, `notes`).

## 2. Security & Reliability Controls
- Authenticated via `get_current_user` (`401` when missing/invalid).
- Ownership enforced via `enforce_ownership(scan.user_id, current_user)` (`403` on cross-user feedback/detail).
- Protected by `scam_scan_rate_limiter` (`429 RATE_LIMIT_EXCEEDED`).
- Never exposes internal exceptions, model `.pkl` artefacts, or raw unmasked OTPs/PAN/account numbers.
