"""FastAPI application entrypoint for ARTHA Platform."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.core.database import check_database_health
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging, correlation_id_ctx, generate_correlation_id
from app.core.observability import ops_metrics
from app.core.security import SecurityHeadersMiddleware
from app.models import User
from app.modules.artha_alert.router import alerts_router, notifications_router
from app.modules.artha_anomaly_detection.router import anomaly_detection_router
from app.modules.artha_connect.router import (
    connections_router,
    consents_router,
    transactions_router,
)
from app.modules.artha_guard.dependencies import require_roles
from app.modules.artha_guard.router import auth_router, users_router
from app.modules.artha_intel.router import intel_router
from app.modules.artha_response.router import cases_router
from app.modules.artha_scam_detection.router import (
    scam_analysis_router,
    scam_detection_router,
)
from app.modules.artha_sentinel.router import risk_router
from app.modules.artha_trace.router import trace_router

logger = logging.getLogger("artha.main")


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    configure_logging(level=settings.log_level, use_json=settings.log_json)
    logger.info("ARTHA backend starting (env=%s, version=%s)", settings.env, settings.app_version)
    yield
    logger.info("ARTHA backend shutting down")


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title="ARTHA Financial Crime Intelligence API",
        version=settings.app_version,
        docs_url=f"{settings.api_prefix}/docs" if settings.env != "production" else None,
        redoc_url=None,
        openapi_url=f"{settings.api_prefix}/openapi.json"
        if settings.env != "production"
        else None,
        lifespan=lifespan,
    )

    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "X-Correlation-ID",
            "Idempotency-Key",
            "X-CSRF-Token",
            "X-ARTHA-Client",
        ],
    )

    @app.middleware("http")
    async def correlation_id_middleware(request: Request, call_next) -> Response:
        corr_id = request.headers.get("X-Correlation-ID") or generate_correlation_id()
        token = correlation_id_ctx.set(corr_id)
        try:
            response = await call_next(request)
            response.headers["X-Correlation-ID"] = corr_id
            ops_metrics.inc("http_requests_total")
            if response.status_code == 401:
                ops_metrics.inc("http_401_unauthorized_total")
            elif response.status_code == 403:
                ops_metrics.inc("http_403_forbidden_total")
            elif response.status_code >= 500:
                ops_metrics.inc("http_5xx_errors_total")
            return response
        finally:
            correlation_id_ctx.reset(token)

    register_exception_handlers(app)

    @app.get("/.well-known/assetlinks.json", include_in_schema=False)
    def android_assetlinks() -> list[dict[str, object]]:
        """Digital Asset Links manifest for Android Credential Manager passkeys."""
        current_settings = get_settings()
        fingerprints = [
            fp.strip()
            for fp in current_settings.android_sha256_fingerprints.split(",")
            if fp.strip()
        ]
        if not fingerprints:
            return []
        return [
            {
                "relation": [
                    "delegate_permission/common.handle_all_urls",
                    "delegate_permission/common.get_login_creds",
                ],
                "target": {
                    "namespace": "android_app",
                    "package_name": current_settings.android_package_name,
                    "sha256_cert_fingerprints": fingerprints,
                },
            }
        ]

    v1_router = APIRouter(prefix=settings.api_prefix)

    @v1_router.get("/health", tags=["Health"])
    def liveness_health() -> dict[str, str]:
        """Liveness probe confirming the API process is responsive."""
        return {
            "status": "ok",
            "service": settings.app_name,
            "version": settings.app_version,
            "environment": settings.env,
        }

    @v1_router.get("/health/ready", tags=["Health"])
    def readiness_health() -> JSONResponse:
        """Readiness probe verifying database connectivity."""
        db_status = check_database_health()
        is_ready = db_status["status"] == "healthy"
        code = status.HTTP_200_OK if is_ready else status.HTTP_503_SERVICE_UNAVAILABLE
        return JSONResponse(
            status_code=code,
            content={
                "status": "ready" if is_ready else "degraded",
                "dependencies": {
                    "database": db_status,
                },
            },
        )

    @v1_router.get("/ops/metrics", tags=["Health"])
    def get_ops_metrics(_: User = Depends(require_roles("analyst", "admin"))) -> dict[str, object]:
        """Role-gated operational metrics without sensitive financial or auth payloads."""
        return {"metrics": ops_metrics.snapshot()}

    v1_router.include_router(auth_router)
    v1_router.include_router(users_router)
    v1_router.include_router(connections_router)
    v1_router.include_router(consents_router)
    v1_router.include_router(transactions_router)
    v1_router.include_router(risk_router)
    v1_router.include_router(trace_router)
    v1_router.include_router(alerts_router)
    v1_router.include_router(notifications_router)
    v1_router.include_router(cases_router)
    v1_router.include_router(intel_router)
    v1_router.include_router(scam_detection_router)
    v1_router.include_router(scam_analysis_router)
    v1_router.include_router(anomaly_detection_router)
    app.include_router(v1_router)
    return app


app = create_app()
