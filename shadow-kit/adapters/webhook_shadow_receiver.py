"""Read-only FastAPI shadow webhook receiver for mirrored bank event envelopes.

Never writes to ARTHA production PostgreSQL tables or core ledgers.
Fails closed if SHADOW_API_KEY or SHADOW_HASH_SALT is missing.
"""

from __future__ import annotations

import hmac
import os
import threading
import time
from collections import defaultdict, deque
from typing import Any

from app.modules.artha_anomaly_detection.baseline_service import (
    DEFAULT_WINDOW_DAYS,
    compute_baseline_snapshot,
    is_causal_prior_transaction,
)
from app.modules.artha_anomaly_detection.detector import detect_transaction_anomalies
from app.modules.artha_anomaly_detection.feature_extractor import (
    extract_anomaly_features,
)
from fastapi import FastAPI, Header, HTTPException, Request, status
from pydantic import BaseModel, Field

from adapters.canonical_mapper import (
    CanonicalShadowTx,
    ConsentError,
    SaltConfigurationError,
    map_record_to_canonical,
)
from intelligence.features import TxnRecord


class _InMemoryWindowLimiter:
    def __init__(self, *, max_requests: int = 120, window_seconds: int = 60) -> None:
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
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail={"code": "RATE_LIMIT_EXCEEDED", "message": "Shadow rate limit exceeded."},
                )
            q.append(now)


class ShadowWebhookEnvelope(BaseModel):
    event: dict[str, Any]
    prior_events: list[dict[str, Any]] = Field(default_factory=list, max_length=500)


def _to_txn_record(tx: CanonicalShadowTx) -> TxnRecord:
    return TxnRecord(
        id=tx.tx_id,
        amount_minor=tx.amount_minor,
        direction=tx.direction.lower(),
        transaction_type=tx.channel,
        counterparty=tx.beneficiary_ref,
        occurred_at=tx.timestamp_utc,
    )


def create_shadow_webhook_app() -> FastAPI:
    app = FastAPI(title="ARTHA Model 2 Read-Only Shadow Receiver", docs_url=None, redoc_url=None)
    limiter = _InMemoryWindowLimiter(max_requests=120, window_seconds=60)

    @app.get("/shadow/v1/health")
    def shadow_health() -> dict[str, str]:
        return {"status": "ok", "mode": "read_only_shadow"}

    @app.post("/shadow/v1/events")
    def receive_shadow_event(
        payload: ShadowWebhookEnvelope,
        request: Request,
        x_shadow_api_key: str | None = Header(default=None, alias="X-Shadow-API-Key"),
    ) -> dict[str, Any]:
        expected_key = os.getenv("SHADOW_API_KEY", "").strip()
        expected_salt = os.getenv("SHADOW_HASH_SALT", "").strip()
        if not expected_key or not expected_salt:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail={
                    "code": "SHADOW_CONFIG_UNAVAILABLE",
                    "message": "Shadow API key or hash salt is not configured; failing closed.",
                },
            )
        if not x_shadow_api_key or not hmac.compare_digest(x_shadow_api_key, expected_key):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={"code": "INVALID_SHADOW_API_KEY", "message": "Invalid shadow API key."},
            )

        client_host = request.client.host if request.client else "unknown"
        limiter.check(client_host)

        try:
            target_tx = map_record_to_canonical(payload.event, raw_ids_enabled=True)
            prior_canon = [
                map_record_to_canonical(item, raw_ids_enabled=True)
                for item in payload.prior_events
            ]
        except SaltConfigurationError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail={"code": exc.code, "message": str(exc)},
            ) from None
        except ConsentError as exc:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"code": exc.code, "message": "Active consent is required."},
            ) from None
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={"code": "INVALID_SHADOW_PAYLOAD", "message": str(exc)},
            ) from None

        target_rec = _to_txn_record(target_tx)
        same_user_prior = [
            _to_txn_record(p)
            for p in prior_canon
            if p.user_ref == target_tx.user_ref
            and is_causal_prior_transaction(
                _to_txn_record(p), as_of_utc=target_tx.timestamp_utc, exclude_transaction_id=target_tx.tx_id
            )
        ]
        snap = compute_baseline_snapshot(
            same_user_prior,
            as_of=target_tx.timestamp_utc,
            exclude_transaction_id=target_tx.tx_id,
            window_days=DEFAULT_WINDOW_DAYS,
        )
        ctx = extract_anomaly_features(target_rec, same_user_prior, snap)
        res = detect_transaction_anomalies(target_rec, ctx)

        return {
            "shadow_mode": True,
            "live_traffic_blocked": False,
            "tx_id": str(target_tx.tx_id),
            "user_ref": target_tx.user_ref,
            "account_ref": target_tx.account_ref,
            "status": res.status,
            "anomaly_score": str(res.anomaly_score) if res.anomaly_score is not None else None,
            "baseline_quality": res.baseline_quality,
            "model_version": res.model_version,
            "indicators": [
                {
                    "code": ind.indicator_code,
                    "category": ind.category,
                    "severity": ind.severity,
                    "title": ind.title,
                    "weight": ind.weight,
                }
                for ind in res.indicators
            ],
            "limitations": res.limitations,
            "disclaimer": (
                "Read-only shadow evaluation; behavioral deviation is never confirmed fraud, "
                "and NORMAL is never guaranteed safe."
            ),
        }

    return app
