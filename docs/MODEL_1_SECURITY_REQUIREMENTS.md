# ARTHA Model 1 — Scam Detection Engine: Security Requirements

**Status:** Mandatory Security Specification (Stage 1 Planning)  

---

## 1. SSRF Prevention & No Blind Fetching

- **Prohibition on Arbitrary URL Fetching:** Model 1 must **never** issue HTTP/HTTPS requests, headless browser loads, or active DNS lookups directly against user-submitted URLs in the initial release.
- **Allowlisted Threat-Intel Only:** Outbound network calls are permitted **only** to explicitly configured, allowlisted threat-intelligence provider endpoints.
- **Reuse `artha_intel` Guardrails:** Every external provider request must pass `validate_outbound_endpoint(endpoint_url, allowed_hosts=..., resolver=...)` from `backend/app/modules/artha_intel/provider.py` (HTTPS-only, exact host allowlist, redirects disabled, strict timeout and byte cap).

---

## 2. DNS Rebinding Protection

- All external threat-intel provider endpoints must resolve via `validate_outbound_endpoint()` immediately prior to connection or through a pinning/validated HTTP transport, rejecting private, loopback, link-local, multicast, reserved, and unspecified IP ranges (`_is_disallowed_ip`).
- User-submitted hostnames are analysed purely lexically (no `socket.getaddrinfo` or outbound TCP/UDP probes on untrusted user inputs in Stage 1/2).

---

## 3. URL Parsing, Canonicalisation & Malformed/Unicode URLs

- **Strict Control-Character Rejection:** Reject URLs containing NUL bytes (`\x00`), ASCII control characters (`0x00`–`0x1F`, `0x7F`), or invalid whitespace.
- **IDNA / Punycode Canonicalisation:** Convert hostnames using Python's strict `idna` encoding (`uts46`/IDNA2008-compatible validation). Capture both `unicode_host` and `ascii_host` (`xn--...`).
- **Homoglyph & Mixed-Script Detection:** Flag hostnames mixing Latin with Cyrillic/Greek/confusable scripts or containing `xn--` punycode impersonating known banking/UPI brands.
- **Authority & Path Tricks:** Detect embedded `userinfo@` (`https://sbi.co.in@evil.example`), backslash confusion (`https://evil.example\@sbi.co.in`), excessive subdomains, and IPv4/IPv6/hex/octal/integer host literals.
- **Safe Error Handling:** Malformed URLs that cannot be parsed must return either a structured `422 VALIDATION_ERROR` or an explicit `malformed_url` high-risk indicator—never an unhandled `500` parser exception.

---

## 4. Input Size & Resource Limits

- **URL Length:** `min_length=4`, `max_length=2048` characters.
- **Message Text Length:** `min_length=3`, `max_length=10_000` characters.
- **Extracted URL Cap per Message:** Analyse at most `10` unique URLs per submitted message to prevent algorithmic DoS (ReDoS / O(N²) regex or feature-extraction amplification).
- **Regex Safety:** All lexical and message extraction patterns must use linear-time / bounded-quantifier regular expressions (no nested backtracking quantifiers).
- **Rate Limiting:** Apply `DistributedRateLimiter` per authenticated `user_id` (30 URL scans/min, 20 message/combined scans/min, 30 feedback submissions/min), failing closed (`503`) in `staging`/`production` when Redis is unavailable.

---

## 5. Prompt Injection & Untrusted Message Content

- **Non-Executable Data Plane:** Submitted messages and URLs are treated strictly as untrusted data. Model 1 uses deterministic parsers and `scikit-learn` statistical/linear models—not an LLM—eliminating prompt-injection execution risks.
- **Safe Output Rendering:** Explanations and `redacted_preview` strings returned by the API must be plain UTF-8 text (never raw HTML/Markdown injection), and web/mobile clients must render them as escaped text nodes.
- **Future LLM Guardrail:** If an LLM explainer is ever proposed in a later milestone, it must require a separate ADR, strict instruction/data separation, and output schema validation.

---

## 6. Sensitive Information & PII in Submitted Messages

- **Pre-Persistence & Pre-Logging Redaction:** Before storing `redacted_preview`, `notes`, or emitting any log line:
  - Reuse `redact_sensitive_text()` from `app.core.logging` and extend/pair it with Model 1 redactors for OTPs, PINs, CVVs, Aadhaar-format 12-digit numbers, PAN-format identifiers (`[A-Z]{5}[0-9]{4}[A-Z]`), and 9–18 digit bank/card numbers.
- **No Raw Secret Storage:** Do not persist full raw user-submitted messages indefinitely by default; store only `message_sha256` / keyed HMAC fingerprint, `redacted_preview` (max 240 chars, masked), extracted indicator fingerprints, and structured assessment results.
- **Keyed Fingerprints:** Reuse `artha_intel/crypto.py` HMAC-SHA256 keyring patterns for sensitive indicator fingerprinting (`upi_vpa`, `phone`, `url_query`).

---

## 7. Threat-Intelligence Provider Data-Sharing Risks

- **Minimal Disclosure:** Never transmit raw message text, sender labels, user IDs, or URL query strings containing session tokens/OTPs to external threat-intel providers.
- **Allowed Outbound Payload:** Only normalised `ascii_host` (domain) or SHA-256 hash of canonicalised scheme+host+path (without sensitive query values) may be queried against allowlisted providers.
- **Provider Provenance:** Tag every threat-intel match with `provider_id`, `is_synthetic`, and `checked_at`.

---

## 8. Access Control, Ownership & Retention

- **Authentication:** Every `/v1/scam-detection/*` endpoint requires `get_current_user` (valid Bearer JWT, active account).
- **Strict Ownership Isolation:** `ScamScan` and `ScamScanFeedback` rows carry `user_id` (indexed). `GET /scans/{scan_id}`, `GET /history`, and `POST /scans/{scan_id}/feedback` must enforce `enforce_ownership(scan.user_id, current_user)`.
- **Retention Policy:** Default configurable retention window (e.g., `ARTHA_SCAM_SCAN_RETENTION_DAYS=90`) for scan history; automated purge/anonymisation job compatibility.

---

## 9. Privacy-Safe Audit Logging

- Emit `record_audit_event()` for scan creation, feedback submission, and any threat-intel provider failures/blocks:
  - Record `actor_id`, `action` (e.g. `scam_scan.url`, `scam_scan.message`, `scam_scan.feedback`), `resource_type="scam_scan"`, `resource_id=str(scan.id)`, `correlation_id`, and non-sensitive metadata (`risk_level`, `risk_score`, `model_version`).
  - **Never** include raw `message_text`, raw full URLs with query params, or unmasked PII in `AuditEvent.metadata_json` or application logs.
