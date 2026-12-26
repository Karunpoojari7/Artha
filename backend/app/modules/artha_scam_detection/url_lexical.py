"""Deterministic URL lexical, domain-impersonation, encoding, and structural analysis."""

from __future__ import annotations

import math
from dataclasses import dataclass

from app.modules.artha_scam_detection.url_normalizer import NormalizedUrl

URL_RULE_VERSION = "m1-url-rules-2026.12"

_SHORTENER_HOSTS = frozenset(
    {
        "bit.ly",
        "tinyurl.com",
        "t.co",
        "rb.gy",
        "cutt.ly",
        "is.gd",
        "shorturl.at",
        "ow.ly",
        "goo.gl",
    }
)

_SUSPICIOUS_TLDS = frozenset(
    {"xyz", "top", "club", "click", "link", "live", "loan", "win", "icu", "buzz", "tk", "ml", "ga"}
)

_OFFICIAL_BRAND_ROOTS: dict[str, frozenset[str]] = {
    "sbi": frozenset({"sbi.co.in", "onlinesbi.sbi", "bank.sbi"}),
    "hdfc": frozenset({"hdfcbank.com"}),
    "icici": frozenset({"icicibank.com"}),
    "axis": frozenset({"axisbank.com"}),
    "kotak": frozenset({"kotak.com"}),
    "npci": frozenset({"npci.org.in"}),
    "uidai": frozenset({"uidai.gov.in"}),
    "paytm": frozenset({"paytm.com"}),
    "phonepe": frozenset({"phonepe.com"}),
    "incometax": frozenset({"incometax.gov.in"}),
    "epfo": frozenset({"epfindia.gov.in"}),
}

_ALL_OFFICIAL_ROOTS = frozenset().union(*_OFFICIAL_BRAND_ROOTS.values())

_SENSITIVE_PATH_TOKENS = (
    "kyc",
    "verify",
    "update-pan",
    "unlock",
    "suspend",
    "refund",
    "claim",
    "otp",
    "login",
    "signin",
    "apk",
)

_CREDENTIAL_QUERY_KEYS = frozenset({"otp", "pin", "mpin", "cvv", "password", "passcode", "pan"})
_REDIRECT_QUERY_KEYS = frozenset(
    {"redirect", "redirect_uri", "next", "url", "target", "dest", "continue", "return_to", "goto"}
)


@dataclass(frozen=True)
class UrlSignal:
    code: str
    severity: str
    title: str
    evidence: str
    weight: int
    rule_version: str = URL_RULE_VERSION


@dataclass(frozen=True)
class UrlLexicalResult:
    signals: tuple[UrlSignal, ...]
    features: dict[str, float]


def _shannon_entropy(text: str) -> float:
    if not text:
        return 0.0
    counts: dict[str, int] = {}
    for ch in text:
        counts[ch] = counts.get(ch, 0) + 1
    n = len(text)
    return -sum((c / n) * math.log2(c / n) for c in counts.values())


def analyze_url_lexical(norm: NormalizedUrl) -> UrlLexicalResult:
    """Extract lexical features and deterministic phishing indicators from a NormalizedUrl."""
    signals: list[UrlSignal] = []
    host = norm.ascii_host
    reg_domain = norm.registrable_domain
    sub = norm.subdomain
    labels = [lbl for lbl in host.split(".") if lbl]
    tld = labels[-1] if labels else ""
    subdomain_depth = len([s for s in sub.split(".") if s]) if sub else 0
    entropy = round(_shannon_entropy(host), 3)
    is_official_domain = reg_domain in _ALL_OFFICIAL_ROOTS

    if not norm.raw_valid:
        signals.append(
            UrlSignal(
                code="MALFORMED_URL",
                severity="high",
                title="Malformed or invalid URL structure",
                evidence=", ".join(norm.parse_warnings) or "Invalid URL syntax",
                weight=25,
            )
        )

    if norm.has_userinfo or norm.has_encoded_authority_trick:
        signals.append(
            UrlSignal(
                code="USERINFO_AUTHORITY_CONFUSION",
                severity="critical",
                title="URL embeds credentials or '@' authority trick",
                evidence="Presence of '@' or '%40' in URL authority can disguise the true destination host.",
                weight=35,
            )
        )

    if norm.has_backslash_trick:
        signals.append(
            UrlSignal(
                code="BACKSLASH_AUTHORITY_CONFUSION",
                severity="high",
                title="Backslash character in URL",
                evidence="Backslashes in URLs can mislead users about the destination domain.",
                weight=25,
            )
        )

    if norm.has_double_encoding or norm.percent_encoded_count >= 6:
        signals.append(
            UrlSignal(
                code="SUSPICIOUS_URL_ENCODING",
                severity="medium",
                title="Excessive or double percent-encoding in URL",
                evidence=(
                    f"Detected {norm.percent_encoded_count} percent-encoded sequences"
                    + (" including double-encoding (%25)." if norm.has_double_encoding else ".")
                ),
                weight=18,
            )
        )

    if norm.is_ip_literal or norm.is_obfuscated_ip:
        signals.append(
            UrlSignal(
                code="IP_LITERAL_HOST",
                severity="medium",
                title="Direct IP or obfuscated numeric host used instead of domain",
                evidence=f"Host '{host}' uses a direct or obfuscated IP address (context check advised).",
                weight=22,
            )
        )

    if norm.port is not None and norm.port not in {80, 443}:
        signals.append(
            UrlSignal(
                code="UNUSUAL_PORT",
                severity="medium",
                title=f"Non-standard port ({norm.port}) specified in URL",
                evidence=f"Standard web traffic uses ports 80/443, not port {norm.port}.",
                weight=16,
            )
        )

    if norm.scheme and norm.scheme not in {"http", "https"}:
        signals.append(
            UrlSignal(
                code="UNUSUAL_SCHEME",
                severity="high",
                title=f"Non-web URL scheme '{norm.scheme}'",
                evidence="Non-HTTP/HTTPS schemes can trigger unexpected local handlers.",
                weight=24,
            )
        )
    elif norm.scheme == "http":
        signals.append(
            UrlSignal(
                code="INSECURE_HTTP_SCHEME",
                severity="low",
                title="Unencrypted HTTP link",
                evidence="Link uses plain HTTP rather than HTTPS.",
                weight=8,
            )
        )

    if norm.has_mixed_script or norm.is_idn:
        sev = "critical" if norm.has_mixed_script else "medium"
        wt = 35 if norm.has_mixed_script else 16
        signals.append(
            UrlSignal(
                code="IDN_HOMOGLYPH_RISK" if norm.has_mixed_script else "PUNYCODE_IDN_DOMAIN",
                severity=sev,
                title="Internationalized / lookalike domain detected",
                evidence=f"Punycode host '{host}' may visually imitate a trusted domain.",
                weight=wt,
            )
        )

    if reg_domain in _SHORTENER_HOSTS or host in _SHORTENER_HOSTS:
        signals.append(
            UrlSignal(
                code="URL_SHORTENER_OBFUSCATION",
                severity="medium",
                title="Shortened URL obscures final destination",
                evidence=f"Domain '{host}' is a URL shortener; final target cannot be verified safely offline.",
                weight=20,
            )
        )

    if tld in _SUSPICIOUS_TLDS:
        signals.append(
            UrlSignal(
                code="SUSPICIOUS_TLD",
                severity="medium",
                title="High-abuse top-level domain",
                evidence=f"Top-level domain '.{tld}' is frequently associated with disposable scam domains.",
                weight=14,
            )
        )

    if subdomain_depth >= 3 and not is_official_domain:
        signals.append(
            UrlSignal(
                code="EXCESSIVE_SUBDOMAINS",
                severity="medium",
                title="Deeply nested subdomain structure",
                evidence=f"Subdomain '{sub}' sits above registrable domain '{reg_domain}'.",
                weight=14,
            )
        )

    for brand, official_roots in _OFFICIAL_BRAND_ROOTS.items():
        if brand in host and reg_domain not in official_roots:
            in_sub = brand in sub
            signals.append(
                UrlSignal(
                    code="BRAND_IMPERSONATION_SUBDOMAIN" if in_sub else "BRAND_IMPERSONATION_DOMAIN",
                    severity="critical",
                    title=f"Potential '{brand.upper()}' brand impersonation outside official domain",
                    evidence=(
                        f"Registrable domain is '{reg_domain}', not an official {brand.upper()} domain."
                    ),
                    weight=38,
                )
            )
            break

    path_lower = norm.path.lower()
    matched_tokens = [tok for tok in _SENSITIVE_PATH_TOKENS if tok in path_lower or tok in host]
    if matched_tokens and not is_official_domain:
        signals.append(
            UrlSignal(
                code="SENSITIVE_LURE_KEYWORDS",
                severity="medium",
                title="Phishing lure keywords in non-official URL",
                evidence=f"Matched keywords: {', '.join(matched_tokens[:4])}",
                weight=15,
            )
        )

    cred_params = [k for k in norm.query_param_keys if k in _CREDENTIAL_QUERY_KEYS]
    if cred_params and not is_official_domain:
        signals.append(
            UrlSignal(
                code="CREDENTIAL_QUERY_PARAMETERS",
                severity="high",
                title="Sensitive credential parameter names in URL query",
                evidence=f"Query parameters reference: {', '.join(cred_params[:4])}",
                weight=22,
            )
        )

    redirect_params = [k for k in norm.query_param_keys if k in _REDIRECT_QUERY_KEYS]
    if redirect_params and (
        "http://" in path_lower
        or "https://" in path_lower
        or "//" in path_lower
        or not is_official_domain
    ):
        signals.append(
            UrlSignal(
                code="REDIRECT_PARAM_MANIPULATION",
                severity="medium",
                title="Redirect parameter may forward user to another destination",
                evidence=f"Query includes redirect-style parameter(s): {', '.join(redirect_params[:3])}",
                weight=18,
            )
        )

    if path_lower.endswith(".apk"):
        signals.append(
            UrlSignal(
                code="APK_DOWNLOAD_LINK",
                severity="critical",
                title="Direct Android APK download link",
                evidence="URL points directly to an '.apk' installer, a common banking malware vector.",
                weight=36,
            )
        )

    digit_count = sum(1 for c in host if c.isdigit())
    hyphen_count = host.count("-")
    features = {
        "host_length": float(len(host)),
        "path_length": float(len(norm.path)),
        "subdomain_depth": float(subdomain_depth),
        "digit_ratio": round(digit_count / max(len(host), 1), 4),
        "hyphen_count": float(hyphen_count),
        "host_entropy": entropy,
        "is_ip": 1.0 if (norm.is_ip_literal or norm.is_obfuscated_ip) else 0.0,
        "is_shortener": 1.0 if (reg_domain in _SHORTENER_HOSTS or host in _SHORTENER_HOSTS) else 0.0,
        "is_http": 1.0 if norm.scheme == "http" else 0.0,
        "is_idn": 1.0 if norm.is_idn else 0.0,
        "percent_encoded_count": float(norm.percent_encoded_count),
        "lure_token_count": float(len(matched_tokens)) if not is_official_domain else 0.0,
    }
    return UrlLexicalResult(signals=tuple(signals), features=features)
