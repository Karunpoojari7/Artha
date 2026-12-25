# Model 1 — Threat-Intelligence Provider Privacy & Data Minimisation

## 1. Strict Data Minimisation
- **Never share message bodies:** User-submitted SMS, WhatsApp, email, or chat text is **never** transmitted to any threat-intelligence provider.
- **Never share raw query tokens/secrets:** `HttpThreatIntelProvider` sends only canonical `ascii_host` and `sha256_prefix` (`url_fingerprint[:16]`)—never full query strings containing OTPs, session tokens, or user identifiers.
- **Privacy-Preserving Lookup Preference:** When integrating Google Web Risk in production, prefer the **Update API (hash-prefix k-anonymity)** over the Lookup API so full URLs are never transmitted externally.

## 2. Credential & Client Isolation
- Provider API keys (`ARTHA_SCAM_THREAT_INTEL_API_KEY`) are stored as `SecretStr` in backend environment variables only.
- Keys are **never** logged and **never** exposed to Next.js (`apps/web`) or Flutter (`apps/mobile`).
- `ScamScanResponse.threat_intel_summary` exposes only `checked`, `status`, `matches`, `provider_ids`, `is_synthetic`, `cache_hit`, and `freshness_seconds`.
