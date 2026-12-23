# ARTHA Security Remediation Register (Milestone 18)

| ID | Severity | Module | Finding | Remediation & Regression Test | Residual Risk |
| --- | --- | --- | --- | --- | --- |
| `M18-01` | **Medium** | `artha_guard` | `/v1/auth/register` and `/v1/auth/refresh` lacked `auth_rate_limiter` enforcement | Added `auth_rate_limiter.check(...)` keyed on `request.client.host` (ignoring spoofable `X-Forwarded-For`); verified in `test_security_assurance_m18.py` | Multi-worker deployments require Redis (`ARTHA_REDIS_URL`) active |
| `M18-02` | **Low** | `artha_intel` | `graph_intel.py` referenced stale `TraceEntity`/`TraceRelationship` attributes (fixed in M17) | Fixed & verified via Playwright live E2E (`3 passed`) and `test_artha_intel.py` | Low |
| `M18-03` | **Medium** | Infra | PostgreSQL 16 & Android SDK unverified on host | Documented exact host blockers (`com.docker.service` stopped; Android SDK absent) | Pilot deployment blocked until verified |
