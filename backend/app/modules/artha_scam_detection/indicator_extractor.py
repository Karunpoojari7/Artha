"""Bounded extraction of URLs, UPI VPAs, phone numbers, and APK references from text."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

_URL_RE = re.compile(r"(?i)\b(?:https?://|www\.)[^\s<>\"'\)\]]{3,512}")
_UPI_VPA_RE = re.compile(r"\b([a-zA-Z0-9._-]{2,64}@[a-zA-Z]{2,32})\b")
_IN_PHONE_RE = re.compile(r"(?<!\d)(?:\+91[\s\-]?)?([6-9]\d{9})(?!\d)")
_APK_REF_RE = re.compile(r"(?i)\b([a-zA-Z0-9_.\-]{2,64}\.apk)\b")


@dataclass(frozen=True)
class ExtractedObservable:
    indicator_type: str
    masked_value: str
    fingerprint: str
    raw_value: str


def _fingerprint(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8", errors="replace")).hexdigest()


def extract_indicators(text: str, *, max_urls: int = 10) -> tuple[list[str], list[ExtractedObservable]]:
    """Extract unique URLs (capped at max_urls) and masked observables from message text."""
    urls: list[str] = []
    seen_urls: set[str] = set()
    for match in _URL_RE.finditer(text):
        u = match.group(0).rstrip(".,;:!?")
        if u not in seen_urls:
            seen_urls.add(u)
            urls.append(u)
            if len(urls) >= max_urls:
                break

    observables: list[ExtractedObservable] = []
    seen_obs: set[str] = set()

    for match in _UPI_VPA_RE.finditer(text):
        vpa = match.group(1).lower()
        # Skip common email domains that look like handle@domain.tld
        if "." in vpa.split("@", 1)[1]:
            continue
        if vpa not in seen_obs:
            seen_obs.add(vpa)
            user_part, handle = vpa.split("@", 1)
            masked = f"{user_part[:2]}***@{handle}"
            observables.append(
                ExtractedObservable(
                    indicator_type="upi_vpa",
                    masked_value=masked,
                    fingerprint=_fingerprint(vpa),
                    raw_value=vpa,
                )
            )
            if len(observables) >= 10:
                break

    for match in _IN_PHONE_RE.finditer(text):
        digits = match.group(1)
        if digits not in seen_obs:
            seen_obs.add(digits)
            observables.append(
                ExtractedObservable(
                    indicator_type="phone",
                    masked_value=f"******{digits[-4:]}",
                    fingerprint=_fingerprint(digits),
                    raw_value=digits,
                )
            )
            if len(observables) >= 15:
                break

    for match in _APK_REF_RE.finditer(text):
        apk = match.group(1)
        if apk.lower() not in seen_obs:
            seen_obs.add(apk.lower())
            observables.append(
                ExtractedObservable(
                    indicator_type="apk_file",
                    masked_value=apk,
                    fingerprint=_fingerprint(apk.lower()),
                    raw_value=apk,
                )
            )

    return urls, observables
