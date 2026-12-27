"""Distributed Redis-backed sliding-window rate limiter with in-memory development fallback."""

from __future__ import annotations

import logging
import os
import threading
import time
import uuid
from collections import defaultdict, deque

from fastapi import status

from app.core.errors import ArthaError

logger = logging.getLogger("artha.rate_limit")


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter (development/test fallback)."""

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


class DistributedRateLimiter:
    """Redis-backed sliding-window rate limiter for multi-worker deployments, with local fallback."""

    def __init__(self, *, max_requests: int = 30, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._fallback = SlidingWindowRateLimiter(
            max_requests=max_requests, window_seconds=window_seconds
        )

    def check(self, key: str) -> None:
        redis_url = os.getenv("ARTHA_REDIS_URL", "")
        env = os.getenv("ARTHA_ENV", "development").lower()
        is_prod_like = env in {"staging", "production"}

        if not redis_url or env == "test":
            if is_prod_like:
                raise ArthaError(
                    code="RATE_LIMITER_UNAVAILABLE",
                    message="Distributed rate limiter (Redis) is required in staging/production.",
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                )
            self._fallback.check(key)
            return

        try:
            import redis  # type: ignore[import-untyped]

            try:
                client = redis.Redis.from_url(
                    redis_url, socket_timeout=0.5, socket_connect_timeout=0.5
                )
                now = time.time()
                cutoff = now - self.window_seconds
                rkey = f"artha:ratelimit:{key}"
                pipe = client.pipeline()
                pipe.zremrangebyscore(rkey, 0, cutoff)
                pipe.zcard(rkey)
                pipe.zadd(rkey, {f"{now}:{uuid.uuid4().hex}": now})
                pipe.expire(rkey, self.window_seconds + 1)
                _, count, _, _ = pipe.execute()
                if int(count) >= self.max_requests:
                    raise ArthaError(
                        code="RATE_LIMIT_EXCEEDED",
                        message="Too many authentication attempts. Please retry later.",
                        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    )
            except redis.exceptions.RedisError as exc:
                raise OSError(str(exc)) from exc
        except ArthaError:
            raise
        except (OSError, ImportError, ValueError, RuntimeError) as exc:  # pragma: no cover - fallback when Redis daemon is absent
            if is_prod_like:
                logger.error("Redis rate limiter failed in %s (%s); failing closed.", env, type(exc).__name__)
                raise ArthaError(
                    code="RATE_LIMITER_UNAVAILABLE",
                    message="Authentication rate-limit service is temporarily unavailable.",
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                ) from None
            logger.warning("Redis rate limiter unavailable (%s); using in-memory fallback.", type(exc).__name__)
            self._fallback.check(key)

    def reset(self) -> None:
        self._fallback.reset()


auth_rate_limiter = DistributedRateLimiter(max_requests=30, window_seconds=60)
