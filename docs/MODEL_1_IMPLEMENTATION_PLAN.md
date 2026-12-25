# ARTHA Model 1 — Scam Detection Engine: Implementation Plan

**Status:** Proposed Plan (Awaiting Approval — No Code Written)  

---

## 1. Existing Components Reused (No Duplication)

- `backend/app/main.py` (`v1_router`, CORS, `SecurityHeadersMiddleware`, `correlation_id_ctx`)
- `backend/app/core/config.py` (`Settings` with `ARTHA_` prefix)
- `backend/app/core/database.py` (`get_db`, `SessionLocal`, PostgreSQL + SQLite test engine)
- `backend/app/core/errors.py` (`ArthaError`, global exception handlers)
- `backend/app/core/logging.py` (`redact_sensitive_text`, JSON structured logging)
- `backend/app/core/rate_limit.py` (`DistributedRateLimiter`)
- `backend/app/modules/artha_guard/dependencies.py` (`get_current_user`, `require_roles`, `enforce_ownership`)
- `backend/app/modules/artha_guard/audit.py` (`record_audit_event`)
- `backend/app/modules/artha_intel/provider.py` (`validate_outbound_endpoint`, `ProviderConfig`, `ProviderHealthState`)
- `backend/app/modules/artha_intel/crypto.py` (HMAC/AEAD keyring helpers, if keyed URL/indicator fingerprints are enabled)
- `tests/conftest.py` (`test_engine`, `client` fixture)

---

## 2. Existing Components Needing Minimal Modification

| File | Planned Minimal Change |
| :--- | :--- |
| `backend/app/core/config.py` | Add typed `ARTHA_SCAM_*` settings (max text length, max URLs per message, retention days, rate-limit caps, model artifact dir, synthetic/allowlisted threat-intel toggle) |
| `backend/app/models/base.py` & `__init__.py` | Add `ScamScan`, `ScamScanIndicator`, `ScamScanFeedback` ORM models |
| `backend/app/main.py` | Register `v1_router.include_router(scam_detection_router)` |
| `apps/web/src/lib/` & `apps/mobile/lib/` | (Later client integration phase) Add typed Model 1 API methods using existing `apiRequest` and `ArthaApiClient` |

---

## 3. Dependencies Assessment

- **Already Installed in `backend/pyproject.toml`:** `fastapi`, `pydantic`, `sqlalchemy`, `alembic`, `redis`, `httpx`, `cryptography`, `scikit-learn>=1.5.0`, `numpy>=1.26.0`, `pytest`, `ruff`.
- **Missing / Optional Dependencies:**
  - **None strictly required for baseline:** Python 3.11 stdlib (`urllib.parse`, `encodings.idna`, `unicodedata`, `re`, `hashlib`, `math`) + `scikit-learn` + `numpy` + `httpx` cover Stage 2–4 cleanly.
  - **Optional (Evaluate before Stage 2):** `tldextract` (or a bundled compact Public Suffix List subset) if exact eTLD+1 domain splitting is required offline without network PSL fetches (`tldextract(..., suffix_list_urls=())`).

---

## 4. Proposed Files & Module Layout

```text
backend/
  alembic/versions/
    0015_artha_scam_detection.py
  app/modules/artha_scam_detection/
    __init__.py
    schemas.py               # Pydantic v2 request/response/error/model-info schemas
    url_normalizer.py        # Strict URL parsing, IDNA/punycode, homoglyph & fingerprint
    url_lexical.py           # Deterministic lexical & brand-impersonation features
    message_analyzer.py      # PII redaction, urgency/coercion/OTP-theft rules
    indicator_extractor.py   # Bounded URL, UPI VPA, phone, APK extraction
    threat_intel_adapter.py  # Synthetic + allowlisted provider lookup via validate_outbound_endpoint
    ml_classifier.py         # Calibrated scikit-learn URL & message baselines + fallback
    risk_aggregator.py       # Evidence fusion, uncertainty states, severity mapping
    explainer.py             # Evidence-backed explanation & safe next-action guidance
    service.py               # Orchestration, DB persistence, ownership, audit events
    router.py                # /v1/scam-detection/* endpoints + DistributedRateLimiter
tests/
  test_scam_detection_url.py
  test_scam_detection_message.py
  test_scam_detection_api_security.py
```

---

## 5. Database Changes Required

New Alembic migration `0015_artha_scam_detection.py` (revising `0014_outbox_and_idempotency`):
1. **`scam_scans`:** `id` (UUID PK), `user_id` (UUID FK -> `users.id`, indexed), `scan_type` (`url|message|combined`), `input_fingerprint` (SHA-256/HMAC), `normalized_host` (nullable string), `redacted_preview` (nullable string <= 240 chars), `channel` (nullable string), `risk_score` (int), `risk_level` (string), `confidence` (float), `uncertainty_state` (string), `scam_category` (string), `summary_explanation` (text), `recommended_actions_json` (JSON/JSONB), `model_info_json` (JSON/JSONB), `threat_intel_json` (JSON/JSONB), `created_at` (tz datetime, indexed).
2. **`scam_scan_indicators`:** `id` (UUID PK), `scan_id` (UUID FK -> `scam_scans.id` ON DELETE CASCADE, indexed), `code` (string), `category` (string), `severity` (string), `title` (string), `evidence` (string, redacted), `weight` (int).
3. **`scam_scan_feedback`:** `id` (UUID PK), `scan_id` (UUID FK -> `scam_scans.id` ON DELETE CASCADE, indexed), `user_id` (UUID FK -> `users.id`, indexed), `label` (string), `reason_code` (nullable string), `notes_redacted` (nullable string), `created_at` (tz datetime).

---

## 6. Key Security Risks & Mitigations

| Risk | Mitigation |
| :--- | :--- |
| SSRF / DNS rebinding via user URLs | Never fetch user URLs; apply `validate_outbound_endpoint` to allowlisted threat-intel providers only |
| IDN homoglyph / punycode spoofing | Strict IDNA normalization + mixed-script confusable detector |
| ReDoS / oversized message DoS | Strict `max_length` bounds, linear regexes, max 10 extracted URLs/message, `DistributedRateLimiter` |
| PII/OTP leakage in DB or logs | Pre-persistence & pre-log redaction (`redact_sensitive_text` + PAN/Aadhaar/OTP/card masks) |
| Cross-user scan history IDOR | Mandatory `get_current_user` + `enforce_ownership(scan.user_id, current_user)` |

---

## 7. Phased Implementation Order

1. **Phase A — Schema & Migration:** Add `ScamScan`, `ScamScanIndicator`, `ScamScanFeedback` models, `ARTHA_SCAM_*` config settings, and migration `0015_artha_scam_detection.py`.
2. **Phase B — Deterministic Core:** Implement `url_normalizer.py`, `url_lexical.py`, `message_analyzer.py`, `indicator_extractor.py`, and unit tests (IDN, malformed URLs, PII redaction, ReDoS bounds).
3. **Phase C — Threat Intel & ML Baselines:** Implement `threat_intel_adapter.py` (synthetic provider + SSRF-guarded adapter), `ml_classifier.py` (calibrated `scikit-learn` baseline with explicit fallback), `risk_aggregator.py`, and `explainer.py`.
4. **Phase D — API, Rate Limits & Persistence:** Implement `schemas.py`, `service.py`, `router.py`, mount in `main.py`, and run full API/IDOR/rate-limit/Ruff/migration tests.
5. **Phase E — Web & Mobile UI Integration (Separate Approval):** Add Scam Scanner views in `apps/web` and `apps/mobile` consuming `/v1/scam-detection/*`.

---

## 8. Testing Plan

- **Unit Tests:** URL normalisation (IP literals, IDN/punycode, `@` authority tricks, control chars, oversized inputs), lexical features, message PII masking, indicator extraction cap (`<=10` URLs), ML fallback behavior, risk aggregation uncertainty states.
- **Security & API Integration Tests:** Auth `401`, cross-user IDOR `403` on `/scans/{id}` and `/feedback`, rate-limit `429` & prod-Redis `503`, SSRF/DNS-rebinding rejection on provider config, audit event creation without raw PII.
- **Quality Gates:** `pytest`, `ruff check`, Alembic `upgrade head` on SQLite & PostgreSQL 16.

---

## 9. Blockers & Unresolved Decisions (For Approval)

1. **eTLD+1 Parsing:** Confirm whether to add `tldextract` (offline PSL mode) to `backend/pyproject.toml` or use a lightweight built-in public-suffix table for Stage 2.
2. **Raw Input Retention:** Confirm the policy of storing **only** `redacted_preview` (max 240 chars) + `input_fingerprint` vs. encrypted full-text retention for analyst review.
3. **Analyst Cross-User Visibility:** Confirm whether `analyst`/`admin` roles should have an explicit `/v1/scam-detection/scans/{scan_id}` override or remain strictly user-scoped in v1.
4. **External Threat-Intel Feeds:** Confirm synthetic-only providers for initial rollout vs. configuring a specific external URL/domain reputation API key.
