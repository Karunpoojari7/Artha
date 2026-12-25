"""Strict URL parsing, IDNA/punycode canonicalisation, eTLD+1 extraction, and encoding checks."""

from __future__ import annotations

import hashlib
import ipaddress
import re
import unicodedata
from dataclasses import dataclass
from urllib.parse import unquote, urlsplit

_CONTROL_CHAR_RE = re.compile(r"[\x00-\x1f\x7f]")
_HEX_OR_INT_IP_RE = re.compile(r"^(?:0x[0-9a-f]+|\d+)$", re.IGNORECASE)
_PCT_ENCODED_RE = re.compile(r"%[0-9a-fA-F]{2}")

# Multi-label public suffixes (India-first + common global ccTLD second-level suffixes).
_MULTI_PART_PUBLIC_SUFFIXES = frozenset(
    {
        "co.in",
        "org.in",
        "gov.in",
        "nic.in",
        "net.in",
        "ac.in",
        "edu.in",
        "res.in",
        "gen.in",
        "firm.in",
        "ind.in",
        "co.uk",
        "org.uk",
        "gov.uk",
        "ac.uk",
        "com.au",
        "net.au",
        "org.au",
        "co.jp",
        "com.sg",
        "com.br",
    }
)


@dataclass(frozen=True)
class NormalizedUrl:
    raw_valid: bool
    scheme: str
    ascii_host: str
    unicode_host: str
    registrable_domain: str
    subdomain: str
    port: int | None
    path: str
    query_param_keys: tuple[str, ...]
    has_query: bool
    has_userinfo: bool
    has_backslash_trick: bool
    is_idn: bool
    has_mixed_script: bool
    is_ip_literal: bool
    is_obfuscated_ip: bool
    percent_encoded_count: int
    has_double_encoding: bool
    has_encoded_authority_trick: bool
    url_fingerprint: str
    parse_warnings: tuple[str, ...]


def _detect_mixed_scripts(host: str) -> bool:
    scripts: set[str] = set()
    for ch in host:
        if not ch.isalpha():
            continue
        name = unicodedata.name(ch, "")
        script = name.split(" ", 1)[0] if name else "UNKNOWN"
        scripts.add(script)
        if len(scripts) > 1:
            return True
    return False


def _safe_idna_encode(host: str) -> tuple[str, str, bool, bool]:
    """Return (ascii_host, unicode_host, is_idn, idna_valid)."""
    cleaned = host.strip().rstrip(".").lower()
    if not cleaned:
        return "", "", False, False
    has_non_ascii = any(ord(c) > 127 for c in cleaned)
    try:
        ascii_host = cleaned.encode("idna").decode("ascii").lower()
    except UnicodeError:
        return cleaned, cleaned, has_non_ascii or "xn--" in cleaned, False

    is_idn = has_non_ascii or "xn--" in ascii_host
    try:
        unicode_host = ascii_host.encode("ascii").decode("idna")
    except UnicodeError:
        unicode_host = cleaned
    return ascii_host, unicode_host, is_idn, True


def split_registrable_domain(ascii_host: str, *, is_ip: bool) -> tuple[str, str]:
    """Split a canonical host into (registrable_domain, subdomain) without network lookups."""
    if not ascii_host or is_ip:
        return ascii_host, ""
    labels = [lbl for lbl in ascii_host.split(".") if lbl]
    if len(labels) <= 2:
        return ascii_host, ""
    last_two = f"{labels[-2]}.{labels[-1]}"
    if last_two in _MULTI_PART_PUBLIC_SUFFIXES and len(labels) >= 3:
        reg = f"{labels[-3]}.{last_two}"
        sub = ".".join(labels[:-3])
        return reg, sub
    reg = last_two
    sub = ".".join(labels[:-2])
    return reg, sub


def normalize_url(raw_url: str) -> NormalizedUrl:
    """Parse and canonicalise an untrusted URL without making any network requests."""
    candidate = raw_url.strip()
    warnings: list[str] = []

    if not candidate or len(candidate) > 2048 or _CONTROL_CHAR_RE.search(candidate):
        fp = hashlib.sha256(candidate.encode("utf-8", errors="replace")).hexdigest()
        return NormalizedUrl(
            raw_valid=False,
            scheme="",
            ascii_host="",
            unicode_host="",
            registrable_domain="",
            subdomain="",
            port=None,
            path="",
            query_param_keys=(),
            has_query=False,
            has_userinfo=False,
            has_backslash_trick=False,
            is_idn=False,
            has_mixed_script=False,
            is_ip_literal=False,
            is_obfuscated_ip=False,
            percent_encoded_count=0,
            has_double_encoding=False,
            has_encoded_authority_trick=False,
            url_fingerprint=fp,
            parse_warnings=("MALFORMED_OR_CONTROL_CHARS",),
        )

    has_backslash_trick = "\\" in candidate
    if has_backslash_trick:
        warnings.append("BACKSLASH_AUTHORITY_CONFUSION")

    pct_matches = _PCT_ENCODED_RE.findall(candidate)
    percent_encoded_count = len(pct_matches)
    has_double_encoding = "%25" in candidate.lower()
    has_encoded_authority_trick = "%40" in candidate.lower()

    if "://" not in candidate:
        candidate_for_parse = f"http://{candidate}"
        warnings.append("MISSING_SCHEME_ASSUMED_HTTP")
    else:
        candidate_for_parse = candidate

    try:
        parsed = urlsplit(candidate_for_parse)
    except ValueError:
        fp = hashlib.sha256(candidate.encode("utf-8", errors="replace")).hexdigest()
        return NormalizedUrl(
            raw_valid=False,
            scheme="",
            ascii_host="",
            unicode_host="",
            registrable_domain="",
            subdomain="",
            port=None,
            path="",
            query_param_keys=(),
            has_query=False,
            has_userinfo=False,
            has_backslash_trick=has_backslash_trick,
            is_idn=False,
            has_mixed_script=False,
            is_ip_literal=False,
            is_obfuscated_ip=False,
            percent_encoded_count=percent_encoded_count,
            has_double_encoding=has_double_encoding,
            has_encoded_authority_trick=has_encoded_authority_trick,
            url_fingerprint=fp,
            parse_warnings=("URL_SPLIT_FAILED",),
        )

    scheme = parsed.scheme.lower()
    if scheme not in {"http", "https"}:
        warnings.append("UNUSUAL_URL_SCHEME")

    has_userinfo = bool(parsed.username or parsed.password or "@" in parsed.netloc)
    if has_userinfo:
        warnings.append("EMBEDDED_USERINFO_AUTHORITY")

    raw_host = unquote(parsed.hostname or "")
    try:
        port = parsed.port
    except ValueError:
        port = None
        warnings.append("INVALID_PORT")

    ascii_host, unicode_host, is_idn, idna_valid = _safe_idna_encode(raw_host)
    if not idna_valid or not ascii_host:
        warnings.append("INVALID_HOSTNAME")

    has_mixed_script = _detect_mixed_scripts(unicode_host)
    if has_mixed_script:
        warnings.append("MIXED_SCRIPT_HOMOGLYPH")

    is_ip_literal = False
    is_obfuscated_ip = False
    try:
        ipaddress.ip_address(ascii_host)
        is_ip_literal = True
    except ValueError:
        if ascii_host and _HEX_OR_INT_IP_RE.match(ascii_host):
            is_obfuscated_ip = True
            warnings.append("OBFUSCATED_NUMERIC_HOST")

    registrable_domain, subdomain = split_registrable_domain(
        ascii_host, is_ip=(is_ip_literal or is_obfuscated_ip)
    )

    path = parsed.path or "/"
    query_keys = tuple(
        part.split("=", 1)[0].lower()
        for part in (parsed.query or "").split("&")
        if part.strip()
    )[:20]

    canonical_for_hash = f"{scheme}://{ascii_host}{path}"
    fingerprint = hashlib.sha256(canonical_for_hash.encode("utf-8", errors="replace")).hexdigest()

    return NormalizedUrl(
        raw_valid=bool(ascii_host and idna_valid and scheme in {"http", "https"}),
        scheme=scheme,
        ascii_host=ascii_host,
        unicode_host=unicode_host,
        registrable_domain=registrable_domain,
        subdomain=subdomain,
        port=port,
        path=path,
        query_param_keys=query_keys,
        has_query=bool(parsed.query),
        has_userinfo=has_userinfo,
        has_backslash_trick=has_backslash_trick,
        is_idn=is_idn,
        has_mixed_script=has_mixed_script,
        is_ip_literal=is_ip_literal,
        is_obfuscated_ip=is_obfuscated_ip,
        percent_encoded_count=percent_encoded_count,
        has_double_encoding=has_double_encoding,
        has_encoded_authority_trick=has_encoded_authority_trick,
        url_fingerprint=fingerprint,
        parse_warnings=tuple(warnings),
    )
