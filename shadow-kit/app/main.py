"""FastAPI entrypoint for ARTHA Zero-Downtime Shadow Kit."""

from __future__ import annotations

from fastapi import FastAPI

from app.api.datasets import datasets_router
from app.api.evaluations import evaluations_router
from app.api.health import health_router
from app.api.reports import reports_router
from app.logging_config import configure_shadow_logging


def create_shadow_app() -> FastAPI:
    configure_shadow_logging()
    app = FastAPI(
        title="ARTHA Zero-Downtime Shadow Kit",
        version="0.1.0",
        docs_url=None,
        redoc_url=None,
    )
    app.include_router(health_router)
    app.include_router(datasets_router)
    app.include_router(evaluations_router)
    app.include_router(reports_router)
    return app


app = create_shadow_app()
