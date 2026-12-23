"""In-memory sliding-window rate limiter for authentication endpoints."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from fastapi import status

from app.core.errors import ArthaError


class SlidingWindowRateLimiter:
    """Thread-safe sliding-window rate limiter (per-process development/pilot guard)."""

    def __init__(self, *, max_requests: int = 20, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str) -> None:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            q = self._hits[key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= self.max_requests:
                raise ArthaError(
                    code="RATE_LIMIT_EXCEEDED",
                    message="Too many authentication attempts. Please retry later.",
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                )
            q.append(now)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


auth_rate_limiter = SlidingWindowRateLimiter(max_requests=30, window_seconds=60)
