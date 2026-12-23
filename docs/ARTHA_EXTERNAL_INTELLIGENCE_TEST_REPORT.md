# ARTHA External Intelligence Test Report (Milestone 15)

**Test Suite:** `tests/test_artha_external_providers.py`

---

## 1. Verified Scenarios

- Non-HTTPS and non-allowlisted host rejection (`403 UNSAFE_PROVIDER_ENDPOINT`, `PROVIDER_HOST_NOT_ALLOWLISTED`).
- DNS rebinding to `169.254.169.254` blocked (`403 PROVIDER_DNS_REBINDING_BLOCKED`).
- Missing provider credentials (`503 PROVIDER_AUTH_MISSING`) and secret non-leakage.
- HTTP `302` redirect blocking (`502 PROVIDER_REDIRECT_BLOCKED`).
- Rate-limit enforcement (`429 PROVIDER_RATE_LIMITED`), oversized response blocking (`502 PROVIDER_RESPONSE_TOO_LARGE`), and timeouts (`504 PROVIDER_TIMEOUT`) with health tracking (`degraded` -> `unavailable`).
- Multi-provider conflict detection (`conflict-domain.example` -> `contested`), stale observation exclusion (`stale-domain.example` -> `stale_only`), simulated outage resilience (`fail-provider.example`), and `intel.multi_provider_queried` audit logging.
