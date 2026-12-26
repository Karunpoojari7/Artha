"""FastAPI routers for Model 1 — Scam Detection (/v1/scam-detection & /v1/scam-analysis)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.rate_limit import DistributedRateLimiter
from app.models import User
from app.modules.artha_guard.dependencies import get_current_user
from app.modules.artha_scam_detection.ml_classifier import check_ml_health
from app.modules.artha_scam_detection.schemas import (
    CombinedScanRequest,
    FeedbackCreateRequest,
    FeedbackResponse,
    MessageScanRequest,
    ScamAnalysisFeedbackRequest,
    ScamModuleHealthResponse,
    ScamScanHistoryResponse,
    ScamScanResponse,
    UrlScanRequest,
)
from app.modules.artha_scam_detection.service import (
    ENGINE_VERSION,
    RULESET_VERSION,
    analyze_message_scan,
    analyze_url_scan,
    get_scan_detail,
    get_scan_history,
    submit_scan_feedback,
)

scam_detection_router = APIRouter(prefix="/scam-detection", tags=["Scam Detection (Model 1)"])
scam_analysis_router = APIRouter(prefix="/scam-analysis", tags=["Scam Analysis (Model 1)"])

scam_scan_rate_limiter = DistributedRateLimiter(max_requests=30, window_seconds=60)


def _run_url_scan(db: Session, user: User, payload: UrlScanRequest) -> ScamScanResponse:
    scam_scan_rate_limiter.check(f"scam:{user.id}")
    return analyze_url_scan(
        db,
        user=user,
        raw_url=payload.url,
        include_threat_intel=payload.include_threat_intel,
    )


def _run_message_scan(db: Session, user: User, payload: MessageScanRequest) -> ScamScanResponse:
    scam_scan_rate_limiter.check(f"scam:{user.id}")
    return analyze_message_scan(
        db,
        user=user,
        message_text=payload.message_text,
        channel=payload.channel,
        include_threat_intel=payload.include_threat_intel,
    )


def _run_combined_scan(db: Session, user: User, payload: CombinedScanRequest) -> ScamScanResponse:
    scam_scan_rate_limiter.check(f"scam:{user.id}")
    if payload.message_text and payload.message_text.strip():
        return analyze_message_scan(
            db,
            user=user,
            message_text=payload.message_text,
            channel=payload.channel,
            include_threat_intel=payload.include_threat_intel,
            explicit_url=payload.url,
        )
    return analyze_url_scan(
        db,
        user=user,
        raw_url=payload.url or "",
        include_threat_intel=payload.include_threat_intel,
    )


def _run_feedback(
    db: Session, user: User, scan_id: uuid.UUID, payload: FeedbackCreateRequest
) -> FeedbackResponse:
    scam_scan_rate_limiter.check(f"scam_fb:{user.id}")
    return submit_scan_feedback(db, user=user, scan_id=scan_id, payload=payload)


@scam_detection_router.get("/health", response_model=ScamModuleHealthResponse)
def scam_detection_health() -> ScamModuleHealthResponse:
    """Module health check reporting engine, ruleset, ML baseline, and retention config."""
    settings = get_settings()
    return ScamModuleHealthResponse(
        status="ok",
        module="artha_scam_detection",
        engine_version=ENGINE_VERSION,
        ruleset_version=RULESET_VERSION,
        ml_status=check_ml_health(),
        threat_intel_enabled=settings.scam_threat_intel_enabled,
        retention_days=settings.scam_scan_retention_days,
    )


@scam_detection_router.post("/url", response_model=ScamScanResponse)
def scan_url(
    payload: UrlScanRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ScamScanResponse:
    """Analyse a suspicious URL without fetching it."""
    return _run_url_scan(db, current_user, payload)


@scam_detection_router.post("/message", response_model=ScamScanResponse)
def scan_message(
    payload: MessageScanRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ScamScanResponse:
    """Analyse a suspicious SMS, WhatsApp, email, or chat message."""
    return _run_message_scan(db, current_user, payload)


@scam_detection_router.post("/analyze", response_model=ScamScanResponse)
def scan_combined(
    payload: CombinedScanRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ScamScanResponse:
    """Combined analysis for a message and/or explicit URL."""
    return _run_combined_scan(db, current_user, payload)


@scam_detection_router.get("/history", response_model=ScamScanHistoryResponse)
def list_scan_history(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    scan_type: str | None = Query(default=None),
    risk_level: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ScamScanHistoryResponse:
    """List scan history scoped to the authenticated user."""
    return get_scan_history(
        db,
        user=current_user,
        limit=limit,
        offset=offset,
        scan_type=scan_type,
        risk_level=risk_level,
    )


@scam_detection_router.get("/scans/{scan_id}", response_model=ScamScanResponse)
def read_scan_detail(
    scan_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ScamScanResponse:
    """Retrieve a single scan assessment owned by the authenticated user."""
    return get_scan_detail(db, user=current_user, scan_id=scan_id)


@scam_detection_router.post(
    "/scans/{scan_id}/feedback",
    response_model=FeedbackResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_scan_feedback(
    scan_id: uuid.UUID,
    payload: FeedbackCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FeedbackResponse:
    """Submit user or analyst feedback on a scan owned by the authenticated user."""
    return _run_feedback(db, current_user, scan_id, payload)


@scam_analysis_router.get("/health", response_model=ScamModuleHealthResponse)
def analyze_health_endpoint() -> ScamModuleHealthResponse:
    """Module health check on /v1/scam-analysis/health."""
    return scam_detection_health()


@scam_analysis_router.get("/scans/{scan_id}", response_model=ScamScanResponse)
def analyze_scan_detail_endpoint(
    scan_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ScamScanResponse:
    """Retrieve a single scan assessment owned by the authenticated user."""
    return get_scan_detail(db, user=current_user, scan_id=scan_id)


@scam_analysis_router.post("/url", response_model=ScamScanResponse)
def analyze_url_endpoint(
    payload: UrlScanRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ScamScanResponse:
    return _run_url_scan(db, current_user, payload)


@scam_analysis_router.post("/message", response_model=ScamScanResponse)
def analyze_message_endpoint(
    payload: MessageScanRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ScamScanResponse:
    return _run_message_scan(db, current_user, payload)


@scam_analysis_router.post("/combined", response_model=ScamScanResponse)
def analyze_combined_endpoint(
    payload: CombinedScanRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ScamScanResponse:
    return _run_combined_scan(db, current_user, payload)


@scam_analysis_router.get("/history", response_model=ScamScanHistoryResponse)
def analyze_history_endpoint(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    scan_type: str | None = Query(default=None),
    risk_level: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ScamScanHistoryResponse:
    return get_scan_history(
        db,
        user=current_user,
        limit=limit,
        offset=offset,
        scan_type=scan_type,
        risk_level=risk_level,
    )


@scam_analysis_router.post(
    "/feedback",
    response_model=FeedbackResponse,
    status_code=status.HTTP_201_CREATED,
)
def analyze_feedback_endpoint(
    payload: ScamAnalysisFeedbackRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FeedbackResponse:
    return _run_feedback(db, current_user, payload.scan_id, payload)
