# ARTHA Threat Intelligence Security & Poisoning Guide

This guide governs the security of `artha_intel` (`backend/app/modules/artha_intel/`), external intelligence providers, and defenses against intelligence poisoning.

---

## 1. Outbound Provider & SSRF Controls (`provider.py`)
- **Explicit Allowlist:** Only pre-registered `ProviderConfig.allowed_host` hostnames are permitted (`validate_outbound_endpoint`). Arbitrary user-supplied URLs are rejected (`403 PROVIDER_HOST_NOT_ALLOWLISTED`).
- **HTTPS Only:** Non-HTTPS endpoints are rejected (`403 UNSAFE_PROVIDER_ENDPOINT`).
- **DNS-Rebinding & Private-IP Blocking:** Resolved IP addresses from `socket.getaddrinfo` are checked with `_is_disallowed_ip()` to block private, loopback, link-local (`169.254.169.254`), multicast, reserved, and unspecified ranges (`403 PROVIDER_DNS_REBINDING_BLOCKED`).
- **Resource Caps:** Providers enforce `timeout_seconds` (default `3.0s`), `max_response_bytes` (`65,536` bytes), `rate_limit_per_min`, and `max_retries`.

## 2. Sensitive Indicator Protection (`crypto.py`)
- **Sensitive Types:** `bank_account`, `phone`, and `device` (`SENSITIVE_INDICATOR_TYPES`).
- **Keyed Fingerprinting:** `compute_keyed_fingerprint` uses `HMAC-SHA256` keyed by `ARTHA_INTEL_HMAC_KEYS` so predictable identifiers cannot be reversed via rainbow tables. `all_candidate_fingerprints()` preserves lookup continuity across key rotations.
- **Authenticated Encryption:** `encrypt_sensitive_indicator_value` encrypts raw values with `AES-256-GCM` (`AEAD1:`) bound to AAD, preventing ciphertext substitution across records.

## 3. Intelligence Poisoning & Epistemic Controls
- **No Auto-Verification:** External or synthetic provider responses are never automatically promoted to `VERIFIED` or treated as established criminal fact.
- **Evidence-Backed Verification:** Transitioning an indicator to `VERIFIED` requires reviewer identity, timestamp, justification reason, and supporting evidence references.
- **Conflict Detection:** Contradictory multi-source intelligence and relationship contradictions are flagged rather than silently overwritten.
