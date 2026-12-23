# ARTHA Intelligence Provider Architecture (Milestone 14)

**Module:** `backend/app/modules/artha_intel/provider.py`

---

## 1. Provider-Independent Adapter

- `IntelProviderAdapter` defines `lookup(indicator_type, indicator_value) -> InfraLookupResult`.
- `SyntheticInfrastructureIntelProvider` provides deterministic synthetic fixtures for domains, DNS resolution, IP reputation, ASN, and hosting context without making outbound network calls.
- Provider failures (simulated via `fail-provider.example`) return safe `503 INTEL_PROVIDER_UNAVAILABLE` errors.

## 2. SSRF & Input Validation

`validate_safe_indicator_value()` enforces:
- Blocks URL schemes (`http://`, `https://`, `file://`, `ftp://`, `gopher://`, `javascript:`, `data:`).
- Blocks private, loopback, link-local, multicast, reserved, and unspecified IP ranges (`127.0.0.1`, `192.168.0.0/16`, `169.254.169.254`, `10.0.0.0/8`, etc.).
- Blocks `localhost`, `.local`, `.internal`, `.localhost`, `.arpa`, `.home`, ports, and paths on domains.
- Includes explicit caveat that shared hosting, IP, or domain associations do not prove common ownership or criminal activity.
