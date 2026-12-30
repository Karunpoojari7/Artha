"""Health and readiness endpoints for ARTHA Zero-Downtime Shadow Kit."""

from __future__ import annotations

import os

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse

health_router = APIRouter(tags=["Shadow Health"])


@health_router.get("/health")
def liveness() -> dict[str, str]:
    return {"status": "ok", "service": "artha-shadow-kit", "mode": "read_only_shadow"}


@health_router.get("/ready")
def readiness() -> JSONResponse:
    has_secret = bool(os.getenv("SHADOW_HASH_SECRET", "").strip())
    has_admin = bool(os.getenv("SHADOW_ADMIN_TOKEN", "").strip())
    ready = has_secret and has_admin
    return JSONResponse(
        status_code=status.HTTP_200_OK if ready else status.HTTP_503_SERVICE_UNAVAILABLE,
        content={
            "status": "ready" if ready else "degraded",
            "checks": {
                "hash_secret_configured": has_secret,
                "admin_token_configured": has_admin,
            },
        },
    )
