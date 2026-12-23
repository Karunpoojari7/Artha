# ARTHA Provider Security Model (Milestone 15)

**Module:** `backend/app/modules/artha_intel/provider.py` (`validate_outbound_endpoint`, `ProtectedProviderTransport`)

---

## 1. Outbound & SSRF Controls

1. **Allowlist-Only Endpoints:** Only registered `ProviderConfig` hosts (`infra.synthetic.artha.local`, `threatfeed.synthetic.artha.local`, `fraudintel.synthetic.artha.local`) over `https://` are permitted; user-supplied arbitrary URLs are rejected (`403 PROVIDER_HOST_NOT_ALLOWLISTED` / `UNSAFE_PROVIDER_ENDPOINT`).
2. **DNS Rebinding & Private-IP Protection:** Every resolved IP from `socket.getaddrinfo` is checked against private, loopback, link-local, multicast, reserved, and unspecified ranges (`403 PROVIDER_DNS_REBINDING_BLOCKED`).
3. **Redirect Blocking:** HTTP `3xx` responses are rejected (`502 PROVIDER_REDIRECT_BLOCKED`).
4. **Timeouts, Size Caps & Rate Limits:** Enforces per-provider `timeout_seconds` (`504 PROVIDER_TIMEOUT`), `max_response_bytes` (`502 PROVIDER_RESPONSE_TOO_LARGE`), `rate_limit_per_min` (`429 PROVIDER_RATE_LIMITED`), and bounded `max_retries`.
5. **Credential Protection:** Provider bearer tokens are loaded from `os.getenv(cfg.auth_env_var)` and are never logged or returned in error payloads.
