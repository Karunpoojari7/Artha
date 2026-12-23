# Developer Security Testing Checklist

Run these checks before merging changes that touch authentication, financial ingestion, evidence handling, intelligence providers, or frontend/mobile security boundaries.

---

## 1. Backend Security & Integrity Suites (`pytest` + `ruff`)

Run from `d:\Artha\ARTHA-Platform`:

```powershell
# Lint check (must report 0 errors)
ruff check .

# Core security & module regression tests
pytest tests/test_artha_guard.py `
       tests/test_artha_connect_security.py `
       tests/test_artha_sentinel_validation.py `
       tests/test_artha_trace_security.py `
       tests/test_artha_alert_security.py `
       tests/test_artha_response_security.py `
       tests/test_artha_intel_security_hardening.py `
       tests/test_enterprise_security.py `
       tests/test_evidence_encryption_and_ratelimit.py `
       tests/test_security_assurance_m18.py
```

> [!WARNING]
> Running `pytest` against local SQLite does **not** verify PostgreSQL-specific concurrency, `BIGINT`/JSONB behavior, or database role permissions. Run `tests/test_postgresql_readiness.py` against a live PostgreSQL 16 instance when Docker/PostgreSQL is available.

## 2. Web Analyst Console (`apps/web`)

Run from `d:\Artha\ARTHA-Platform\apps\web`:

```powershell
npm run lint
npm test
npm run build
npm audit --omit=dev
```

## 3. Mobile Analyst App (`apps/mobile`)

Run from `d:\Artha\ARTHA-Platform\apps\mobile`:

```powershell
flutter analyze
flutter test
```

## 4. Pre-PR Manual Review Questions

- [ ] Does every new/modified endpoint enforce authentication, RBAC, and `enforce_ownership()`?
- [ ] Are monetary amounts represented in integer paise (`BIGINT`), with zero `float` math?
- [ ] Are any new outbound HTTP calls restricted to allowlisted providers with SSRF/DNS-rebinding guards?
- [ ] Are new secrets injected via environment/KMS variables with no hardcoded fallbacks in `staging`/`production`?
- [ ] Are all user-controlled filenames, CSV cells, and error messages sanitized against traversal, formula injection, and stack-trace leakage?
