"""Future read-only mirrored webhook security verifier (HMAC + freshness + replay guard)."""

from __future__ import annotations

import hashlib
import hmac
import threading
import time
from collections import OrderedDict


class WebhookSecurityError(PermissionError):
    """Raised on invalid HMAC signature, stale timestamp, or replay nonce."""


class ReplayNonceStore:
    def __init__(self, *, max_entries: int = 10_000, ttl_seconds: int = 600) -> None:
        self._seen: OrderedDict[str, float] = OrderedDict()
        self._lock = threading.Lock()
        self._max_entries = max_entries
        self._ttl = ttl_seconds

    def check_and_store(self, nonce: str, *, now: float | None = None) -> None:
        ts = now if now is not None else time.time()
        with self._lock:
            expired = [k for k, v in self._seen.items() if ts - v > self._ttl]
            for k in expired:
                del self._seen[k]
            if nonce in self._seen:
                raise WebhookSecurityError("WEBHOOK_REPLAY_DETECTED")
            self._seen[nonce] = ts
            while len(self._seen) > self._max_entries:
                self._seen.popitem(last=False)


def verify_webhook_signature(
    *,
    raw_body: bytes,
    signature_hex: str,
    timestamp_epoch: int,
    nonce: str,
    secret: str,
    nonce_store: ReplayNonceStore,
    max_skew_seconds: int = 300,
    now: float | None = None,
) -> None:
    if not secret.strip():
        raise WebhookSecurityError("WEBHOOK_SECRET_MISSING")
    ts_now = now if now is not None else time.time()
    if abs(ts_now - timestamp_epoch) > max_skew_seconds:
        raise WebhookSecurityError("WEBHOOK_TIMESTAMP_STALE")
    signed_payload = f"{timestamp_epoch}.{nonce}.".encode() + raw_body
    expected = hmac.new(secret.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature_hex.strip().lower()):
        raise WebhookSecurityError("WEBHOOK_SIGNATURE_INVALID")
    nonce_store.check_and_store(nonce, now=ts_now)
