# ARTHA Model 1 — Threat Intelligence Verification

**Date:** 2026-12-26  
**Implementation:** `backend/app/modules/artha_scam_detection/threat_intel_adapter.py`, `backend/app/modules/artha_scam_detection/service.py`

---

## 1. Active Provider Status
- **Active Provider:** **abuse.ch URLhaus Community API** (`UrlhausProvider`, `provider_id="urlhaus_community"`, `is_synthetic=False`) via `URLHAUS_ENABLED=true` and `URLHAUS_AUTH_KEY` in `.env`.
- **Disabled Providers:** Google Web Risk (`ARTHA_WEB_RISK_ENABLED=false`) and OpenPhish (not enabled).
- **Endpoint & Auth:** `POST https://urlhaus-api.abuse.ch/v1/url/` with `Auth-Key` HTTP header and `url=<canonical_url>` form data (`validate_outbound_endpoint`, `follow_redirects=False`, timeout `3.0s`, TTL cache `300s`, rate limit `60/min`).
- **Privacy & Security:** `URLHAUS_AUTH_KEY` is never exposed in logs, frontend code, API responses, or Git. Submitted suspicious URLs are never fetched or visited by ARTHA.

---

## 2. Live URLhaus API Verification (Actual External Requests)

### A. Confirmed Malware Positive Detection
- **Source:** Official URLhaus recent feed (`GET https://urlhaus-api.abuse.ch/v1/urls/recent/limit/25/`).
- **URLhaus Entry Metadata:**
  - `id`: `"4349845"`
  - `url_status`: `"online"`
  - `threat`: `"malware_download"`
  - `date_added`: `"2026-12-26 17:05:12 UTC"`
  - `reporter`: `"wristhulk"`
  - `query_status`: `"ok"` (`HTTP 200`)
- **ARTHA End-to-End Result (`POST /v1/scam-analysis/url`):**
  - `classification`: `"MALICIOUS"`
  - `risk_level`: `"critical"`, `risk_score`: `75`
  - `scam_category`: `"malware_distribution"` (not mislabelled as financial phishing)
  - `threat_intel`: `{"checked": true, "status": "completed", "matches": 1, "provider_ids": ["urlhaus_community"], "is_synthetic": false}`
  - `indicator`: `code="THREAT_INTEL_MATCH"`, `title="Matched URLhaus malware-distribution intelligence"`, `evidence="URLhaus confirmed malware URL (threat=malware_download, status=online)."`

### B. Unknown URL, Invalid Auth & Live Timeout
- **Unknown URL (`https://www.google.com/`):** `HTTP 200`, `query_status="no_results"` → ARTHA `classification="NO_KNOWN_THREATS_DETECTED"`, `risk_level="low"`, `risk_score=8`, `matches=0`.
- **Invalid `Auth-Key` (Live HTTP):** `HTTP 403` → `checked=False, status="unavailable"`.
- **Provider Timeout (`1ms`, Live HTTP):** `ConnectTimeout` → `checked=False, status="unavailable"`.
- **Inactive/Offline URLhaus Entry (`url_status="offline"`):** Not present in the top-25 recent URLhaus feed at verification time (all 25 recent entries had `url_status="online"`).

---

## 3. Mocked Unit Test Coverage (`tests/test_scam_detection_threat_intel.py`)
- Executed inside Docker `backend` via `httpx.MockTransport` (`URLHAUS_UNIT_TESTS_PASSED`): verified `query_status="ok"`, `query_status="no_results"`, `HTTP 401`, `HTTP 429` (`degraded`), timeout (`unavailable`), and `Auth-Key` header isolation.

---

## 4. Terms & Licensing Note
- **URLhaus Community API Fair-Use:** Subject to abuse.ch non-commercial / fair-use terms. Commercial deployment requires verifying abuse.ch commercial licensing or using a commercially licensed feed.

---

## 5. Post-URLhaus Regression Audit Summary (2026-12-26)
- **Secret Scan (`git diff` across modified backend & test files):** `0` secret matches found.
- **Classification & Isolation Checks (Live + Docker):**
  - URLhaus malware match (`id=4349845`) classified as `MALICIOUS` with `scam_category="malware_distribution"` (not `credential_phishing`).
  - Financial phishing URL (`https://sbi-kyc-update.top/login`) classified as `MALICIOUS` with `scam_category="credential_phishing"`.
  - Unrelated/unknown URL (`https://www.google.com/`) classified as `NO_KNOWN_THREATS_DETECTED` (`matches=0`).
  - Ownership (`403` cross-user isolation), scan history (`total=1`), feedback (`201`), TTL cache (`cache_hit=True` on repeat), and evidence deduplication all passed.
- **Web Regression (`apps/web`):** `npm test` **10/10 files, 29/29 tests passed**; `npx tsc --noEmit` **0 errors**.
- **Blocked / Remaining Limitations:**
  - `pytest` and `ruff` could not run on the Windows host (`psycopg` and `ruff` not installed on host Python; verified via Docker container checks and live API tests).
  - No genuine `offline`/inactive URLhaus entry was present in the top-25 recent feed at verification time, so inactive URL handling is not claimed as live-tested.
  - Controlled internal testing: **APPROVED** (not approved for external commercial production without commercial threat-intel licensing and full-corpus evaluation).

---

## 6. Full Docker Backend Verification (2026-12-26)
- **Complete `pytest` Suite (`docker compose exec -T backend pytest /app/tests -q`):** **157 passed, 0 failed, 4 skipped** (in `252.60s`).
- **Ruff (`ruff check --config /app/pyproject.toml --ignore EXE002` on modified backend & test files):** **All checks passed!**
- **Database & Readiness:** `alembic current` at `0016_scam_versions_retention (head)`; `GET /v1/health/ready` returned `200 OK` (`database: healthy`).
- **Runtime Provider State:** `URLHAUS_ENABLED=True`, `ARTHA_WEB_RISK_ENABLED=False`.
- **Gitignore:** `.env` confirmed ignored by `.gitignore`.
