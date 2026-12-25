# Model 1 — URL Detection Engine (`artha_scam_detection`)

## 1. Architecture & Components
1. **URL Normalisation (`url_normalizer.py`):**
   - Zero-network RFC-style parsing via `urlsplit`, rejecting NUL/control characters and inputs `> 2048` characters.
   - Strict IDNA/punycode encoding (`ascii_host` + `unicode_host`) and mixed-script homoglyph detection.
   - Registrable domain (`registrable_domain`) vs. `subdomain` splitting using `_MULTI_PART_PUBLIC_SUFFIXES` (e.g. `.co.in`, `.gov.in`, `.org.in`, `.co.uk`, `.com.au`).
   - Percent-encoding inspection (`percent_encoded_count`, `%25` double-encoding, `%40` authority tricks), backslash tricks, `userinfo@`, IPv4/IPv6/hex/int host literals, and port extraction.
2. **URL Lexical & Domain Analysis (`url_lexical.py`, `URL_RULE_VERSION = "m1-url-rules-2026.12"`):**
   - Every rule emits a stable `code`, human-readable `title`/`evidence`, `severity`, `weight`, and `rule_version`.
   - Separates official brand registrable domains (`sbi.co.in`, `onlinesbi.sbi`, `hdfcbank.com`, `icicibank.com`, `axisbank.com`, `kotak.com`, `npci.org.in`, `uidai.gov.in`, `paytm.com`, `phonepe.com`, `incometax.gov.in`, `epfindia.gov.in`) from lookalike domains and misleading subdomains (`BRAND_IMPERSONATION_SUBDOMAIN` / `BRAND_IMPERSONATION_DOMAIN`).
   - Does **not** treat HTTPS as proof of legitimacy, does **not** penalise legitimate long URLs for length alone, does **not** assume every IP-literal URL is critical, and does **not** flag `kyc`/`login`/`verify` paths on verified official banking domains.
3. **Threat-Intel Integration (`threat_intel_adapter.py`):**
   - Queries synthetic/allowlisted feeds using only `ascii_host` and `url_fingerprint`, guarded by `validate_outbound_endpoint()`.
4. **Orchestration (`service.py`):**
   - Returns `normalized_url` (`registrable_domain`, `subdomain`, `is_idn`), `url_features`, `indicators` (with `rule_version`), `analysis_status`, `model_info`, and `recommended_actions`.
